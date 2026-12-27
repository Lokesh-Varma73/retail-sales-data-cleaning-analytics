"""Clean the raw retail sales data with documented, principled rules.

Every rule records how many rows it affected in a data-quality report
(see ``reports/data_quality_report.md`` / ``.json``) so the cleaning is
auditable rather than a black box.

Rules, in order:
1. Normalise text: strip whitespace; map known spelling/casing variants of
   city, category, payment method, status, channel, segment and gender to
   one canonical value each. Product names are mapped to a canonical list.
2. Parse numbers: strip currency symbols (₹, Rs.), thousand separators,
   ``%`` and ``pcs``; anything unparseable becomes NaN.
3. Parse dates from the four mixed formats; unparseable dates are dropped
   (an order without a trustworthy date cannot be used in trend analysis).
4. Drop exact duplicate rows, then duplicate ``order_id`` rows (keep first).
5. Drop invalid transactions: quantity <= 0 or missing, unit price <= 0 or
   missing, discount outside 0-70%. Returns are identified by
   ``order_status`` -- never by negative quantity -- so negative-quantity
   rows are treated as data-entry errors, not returns.
6. Remove extreme unit-price outliers per product
   (price > Q3 + 3 x IQR within the same product, so legitimately
   expensive products such as laptops are not penalised).
7. Missing values: city / payment / segment / gender / channel -> "Unknown";
   customer_id -> "UNKNOWN" (excluded from customer counts);
   missing discount -> 0% (no discount recorded); impossible ages
   (<16 or >90) -> NaN, then age is median-imputed with an ``age_imputed``
   flag so the imputation stays visible.
8. Recompute money from source fields instead of trusting the raw total:
   ``gross_amount = quantity * unit_price``,
   ``discount_amount = gross * discount_pct / 100``,
   ``net_amount = gross - discount_amount`` and
   ``revenue_recognised = net_amount`` for completed orders, else 0.
   Rows whose raw total disagreed with the recomputed net amount are
   flagged in ``total_mismatch_flag``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_PATH = PROJECT_ROOT / "data" / "raw" / "retail_sales_raw.csv"
CLEAN_PATH = PROJECT_ROOT / "data" / "processed" / "retail_sales_cleaned.csv"

MISSING_TOKENS = {"", "na", "n/a", "null", "none", "-", "nan"}

CITY_MAP = {
    "hyderabad": "Hyderabad", "hyd": "Hyderabad", "hyderbad": "Hyderabad",
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "banglore": "Bengaluru",
    "chennai": "Chennai", "madras": "Chennai",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "delhi": "Delhi", "new delhi": "Delhi",
    "pune": "Pune", "poona": "Pune",
    "kolkata": "Kolkata", "calcutta": "Kolkata",
    "ahmedabad": "Ahmedabad", "ahemdabad": "Ahmedabad",
}
CATEGORY_MAP = {
    "electronics": "Electronics", "electronic": "Electronics",
    "clothing": "Clothing", "apparel": "Clothing",
    "home & kitchen": "Home & Kitchen", "home and kitchen": "Home & Kitchen",
    "home&kitchen": "Home & Kitchen",
    "beauty": "Beauty", "beauty & personal care": "Beauty",
    "sports": "Sports", "sports & fitness": "Sports",
    "grocery": "Grocery", "groceries": "Grocery",
}
PAYMENT_MAP = {
    "upi": "UPI", "upi payment": "UPI",
    "credit card": "Credit Card", "cc": "Credit Card", "creditcard": "Credit Card",
    "debit card": "Debit Card", "dc": "Debit Card", "debitcard": "Debit Card",
    "cash on delivery": "Cash on Delivery", "cod": "Cash on Delivery",
    "cash": "Cash on Delivery",
    "net banking": "Net Banking", "netbanking": "Net Banking",
    "internet banking": "Net Banking",
}
STATUS_MAP = {
    "completed": "Completed", "delivered": "Completed", "success": "Completed",
    "returned": "Returned", "return": "Returned",
    "cancelled": "Cancelled", "canceled": "Cancelled",
}
SEGMENT_MAP = {
    "new": "New", "regular": "Regular", "premium": "Premium", "gold": "Premium",
}
CHANNEL_MAP = {
    "online": "Online", "e-commerce": "Online",
    "store": "Store", "offline": "Store",
}
GENDER_MAP = {
    "male": "Male", "m": "Male", "female": "Female", "f": "Female",
    "other": "Other", "o": "Other",
}

DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y", "%d.%m.%Y"]


def _normalise_key(value) -> str | None:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    text = re.sub(r"\s+", " ", str(value).strip().lower())
    return None if text in MISSING_TOKENS else text


def standardise(value, mapping: dict, default: str = "Unknown") -> str:
    key = _normalise_key(value)
    if key is None:
        return default
    return mapping.get(key, default)


def parse_number(value) -> float:
    """Parse '₹1,299.00', 'Rs. 499', '10%', '2 pcs' -> float; else NaN."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return np.nan
    if isinstance(value, (int, float, np.integer, np.floating)):
        return float(value)
    text = str(value).strip().lower()
    if text in MISSING_TOKENS:
        return np.nan
    text = (
        text.replace("₹", "").replace("rs.", "").replace("rs", "")
        .replace(",", "").replace("%", "").replace("pcs", "").strip()
    )
    try:
        return float(text)
    except ValueError:
        return np.nan


def parse_date(value) -> pd.Timestamp:
    key = _normalise_key(value)
    if key is None:
        return pd.NaT
    for fmt in DATE_FORMATS:
        try:
            return pd.Timestamp(pd.to_datetime(key, format=fmt))
        except (ValueError, TypeError):
            continue
    return pd.NaT


def canonical_product(value) -> str:
    key = _normalise_key(value)
    if key is None:
        return "Unknown"
    # Title-case, but keep units such as 500g / 5kg / 1L readable.
    text = key.title()
    text = re.sub(r"(\d+)(G|Kg|L)\b", lambda m: m.group(1) + m.group(2).lower()
                  if m.group(2) != "L" else m.group(1) + "L", text)
    return text.replace("Led ", "LED ")


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Return (cleaned_df, data_quality_report)."""
    report: dict = {"rows_raw": int(len(df)), "steps": []}
    df = df.copy()

    def record(step: str, before: int, note: str = ""):
        report["steps"].append({
            "step": step,
            "rows_before": int(before),
            "rows_after": int(len(df)),
            "rows_removed": int(before - len(df)),
            "note": note,
        })

    # 1. Standardise text fields.
    df["city"] = df["city"].map(lambda v: standardise(v, CITY_MAP))
    df["category"] = df["category"].map(lambda v: standardise(v, CATEGORY_MAP))
    df["payment_method"] = df["payment_method"].map(
        lambda v: standardise(v, PAYMENT_MAP))
    df["order_status"] = df["order_status"].map(
        lambda v: standardise(v, STATUS_MAP))
    df["customer_segment"] = df["customer_segment"].map(
        lambda v: standardise(v, SEGMENT_MAP))
    df["sales_channel"] = df["sales_channel"].map(
        lambda v: standardise(v, CHANNEL_MAP))
    df["gender"] = df["gender"].map(lambda v: standardise(v, GENDER_MAP))
    df["product_name"] = df["product_name"].map(canonical_product)
    df["customer_id"] = df["customer_id"].map(
        lambda v: "UNKNOWN" if _normalise_key(v) is None
        else str(v).strip().upper())
    df["order_id"] = df["order_id"].astype(str).str.strip().str.upper()

    # 2. Parse numbers.
    for col in ["quantity", "unit_price", "discount_pct",
                "total_amount", "customer_age"]:
        df[col] = df[col].map(parse_number)

    # 3. Parse dates; drop unparseable.
    before = len(df)
    df["order_date"] = df["order_date"].map(parse_date)
    df = df[df["order_date"].notna()].copy()
    record("Drop rows with missing/unparseable order_date", before)

    # 4. Duplicates.
    before = len(df)
    df = df.drop_duplicates().copy()
    record("Drop exact duplicate rows", before)
    before = len(df)
    df = df.drop_duplicates(subset="order_id", keep="first").copy()
    record("Drop duplicate order_id rows (keep first)", before)

    # 5. Invalid transactions.
    before = len(df)
    df = df[df["quantity"].notna() & (df["quantity"] > 0)].copy()
    record("Drop missing/non-positive quantity", before,
           "Returns use order_status, so negative quantity = data error.")
    df["quantity"] = df["quantity"].round().astype(int)

    before = len(df)
    df = df[df["unit_price"].notna() & (df["unit_price"] > 0)].copy()
    record("Drop missing/non-positive unit_price", before)

    missing_discount = int(df["discount_pct"].isna().sum())
    df["discount_pct"] = df["discount_pct"].fillna(0.0)
    before = len(df)
    df = df[df["discount_pct"].between(0, 70)].copy()
    record("Drop discount_pct outside 0-70%", before,
           f"{missing_discount} missing discounts treated as 0% before this check.")

    before = len(df)
    df = df[df["order_status"].isin(["Completed", "Returned", "Cancelled"])].copy()
    record("Drop rows with unrecognised order_status", before)

    # 6. Per-product extreme price outliers (Q3 + 3*IQR within product).
    before = len(df)
    keep = pd.Series(True, index=df.index)
    for _, group in df.groupby("product_name"):
        q1, q3 = group["unit_price"].quantile([0.25, 0.75])
        fence = q3 + 3 * (q3 - q1)
        keep.loc[group.index] = group["unit_price"] <= fence
    df = df[keep].copy()
    record("Remove extreme unit-price outliers (per-product Q3 + 3*IQR)",
           before, "Grouped by product so high-ticket items are not "
                   "penalised for costing more than other categories.")

    # 7. Age: impossible -> NaN -> median imputation with flag.
    df.loc[~df["customer_age"].between(16, 90), "customer_age"] = np.nan
    median_age = float(df["customer_age"].median())
    df["age_imputed"] = df["customer_age"].isna()
    df["customer_age"] = df["customer_age"].fillna(median_age).round().astype(int)
    report["age_median_imputed"] = median_age
    report["ages_imputed"] = int(df["age_imputed"].sum())

    # 8. Recompute money; flag raw-total mismatches.
    df["gross_amount"] = (df["quantity"] * df["unit_price"]).round(2)
    df["discount_amount"] = (df["gross_amount"] * df["discount_pct"] / 100).round(2)
    df["net_amount"] = (df["gross_amount"] - df["discount_amount"]).round(2)
    df["revenue_recognised"] = np.where(
        df["order_status"] == "Completed", df["net_amount"], 0.0)
    df["total_mismatch_flag"] = (
        df["total_amount"].isna()
        | ((df["total_amount"] - df["net_amount"]).abs() > 1.0)
    )
    report["total_mismatch_rows"] = int(df["total_mismatch_flag"].sum())

    # Derived date fields.
    df["order_date"] = pd.to_datetime(df["order_date"])
    df["year"] = df["order_date"].dt.year
    df["month"] = df["order_date"].dt.month
    df["year_month"] = df["order_date"].dt.strftime("%Y-%m")
    df["weekday"] = df["order_date"].dt.day_name()
    df["is_returned"] = df["order_status"] == "Returned"
    df["is_completed"] = df["order_status"] == "Completed"

    df = df.sort_values(["order_date", "order_id"]).reset_index(drop=True)
    columns = [
        "order_id", "order_date", "year", "month", "year_month", "weekday",
        "customer_id", "customer_segment", "customer_age", "age_imputed",
        "gender", "city", "category", "product_name", "quantity",
        "unit_price", "discount_pct", "gross_amount", "discount_amount",
        "net_amount", "revenue_recognised", "total_amount",
        "total_mismatch_flag", "payment_method", "sales_channel",
        "order_status", "is_completed", "is_returned",
    ]
    df = df[columns]
    report["rows_cleaned"] = int(len(df))
    report["rows_removed_total"] = int(report["rows_raw"] - len(df))
    report["missing_after_cleaning"] = {
        c: int(df[c].isna().sum()) for c in df.columns if df[c].isna().any()
    }
    report["unknown_counts"] = {
        c: int((df[c] == "Unknown").sum())
        for c in ["city", "payment_method", "customer_segment",
                  "sales_channel", "gender"]
    }
    report["unknown_customer_rows"] = int((df["customer_id"] == "UNKNOWN").sum())
    return df, report


def write_quality_report(report: dict, reports_dir: Path) -> None:
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "data_quality_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8")
    lines = [
        "# Data Quality Report",
        "",
        f"- Rows in raw data: **{report['rows_raw']:,}**",
        f"- Rows after cleaning: **{report['rows_cleaned']:,}**",
        f"- Rows removed: **{report['rows_removed_total']:,}**",
        f"- Ages median-imputed ({report['age_median_imputed']:.0f}): "
        f"{report['ages_imputed']:,}",
        f"- Rows where the raw total disagreed with the recomputed net "
        f"amount: {report['total_mismatch_rows']:,}",
        f"- Rows with unknown customer: {report['unknown_customer_rows']:,}",
        "",
        "| Step | Rows before | Rows after | Removed | Note |",
        "|---|---:|---:|---:|---|",
    ]
    for s in report["steps"]:
        lines.append(
            f"| {s['step']} | {s['rows_before']:,} | {s['rows_after']:,} "
            f"| {s['rows_removed']:,} | {s['note']} |")
    lines += ["", "## Unknown values kept (not dropped)", ""]
    for col, n in report["unknown_counts"].items():
        lines.append(f"- `{col}` = Unknown: {n:,} rows")
    lines += [
        "",
        "Missing city/payment/segment/channel/gender values are kept as "
        "`Unknown` instead of dropping otherwise-valid orders; they are "
        "excluded from rankings of that dimension. Missing discounts are "
        "treated as 0%. Revenue is always recomputed from quantity, unit "
        "price and discount, and only completed orders recognise revenue.",
        "",
    ]
    (reports_dir / "data_quality_report.md").write_text(
        "\n".join(lines), encoding="utf-8")


def main() -> tuple[Path, dict]:
    raw = pd.read_csv(RAW_PATH, dtype=str, keep_default_na=False)
    # Empty strings should be treated as missing by the cleaners; keep
    # numeric-looking strings as-is for parse_number to handle.
    raw = raw.replace({"": np.nan})
    cleaned, report = clean(raw)
    CLEAN_PATH.parent.mkdir(parents=True, exist_ok=True)
    out = cleaned.copy()
    out["order_date"] = out["order_date"].dt.strftime("%Y-%m-%d")
    out.to_csv(CLEAN_PATH, index=False)
    write_quality_report(report, PROJECT_ROOT / "reports")
    print(f"Cleaned dataset written: {CLEAN_PATH} "
          f"({report['rows_raw']:,} raw -> {report['rows_cleaned']:,} cleaned)")
    return CLEAN_PATH, report


if __name__ == "__main__":
    main()
