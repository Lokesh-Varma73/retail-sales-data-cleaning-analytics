"""Analysis, charts, Excel report, SQL results and dashboard generation."""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CLEAN_PATH = PROJECT_ROOT / "data" / "processed" / "retail_sales_cleaned.csv"
REPORTS = PROJECT_ROOT / "reports"
FIGURES = REPORTS / "figures"
SQL_RESULTS = REPORTS / "sql_results"
DOCS = PROJECT_ROOT / "docs"

NAVY = "#1f3a5f"
TEAL = "#0e7c7b"
ORANGE = "#e8833a"
GREY = "#6b7280"
PALETTE = ["#1f3a5f", "#0e7c7b", "#e8833a", "#7c5cbf", "#c94f7c",
           "#4c956c", "#d9a441", "#5b8e7d"]


def load_clean() -> pd.DataFrame:
    df = pd.read_csv(CLEAN_PATH, parse_dates=["order_date"])
    return df


def inr(value: float) -> str:
    """Format rupees in Indian style, e.g. ₹1.24 crore / ₹8.42 lakh."""
    if abs(value) >= 1e7:
        return f"₹{value / 1e7:.2f} crore"
    if abs(value) >= 1e5:
        return f"₹{value / 1e5:.2f} lakh"
    return f"₹{value:,.0f}"


def compute_kpis(df: pd.DataFrame) -> dict:
    completed = df[df["order_status"] == "Completed"]
    returned = df[df["order_status"] == "Returned"]
    revenue = float(completed["net_amount"].sum())
    orders = int(completed["order_id"].nunique())
    kpis = {
        "total_revenue": revenue,
        "completed_orders": orders,
        "total_orders_cleaned": int(len(df)),
        "unique_customers": int(
            df.loc[df["customer_id"] != "UNKNOWN", "customer_id"].nunique()),
        "average_order_value": revenue / orders if orders else 0.0,
        "units_sold": int(completed["quantity"].sum()),
        "return_rate_pct": 100 * len(returned) / len(df) if len(df) else 0.0,
        "returned_orders": int(len(returned)),
        "returned_value": float(returned["net_amount"].sum()),
        "cancelled_orders": int((df["order_status"] == "Cancelled").sum()),
        "average_discount_pct": float(completed["discount_pct"].mean()),
        "date_from": str(df["order_date"].min().date()),
        "date_to": str(df["order_date"].max().date()),
    }
    for label, col in [("category", "category"), ("city", "city"),
                       ("product", "product_name")]:
        grouped = (completed[completed[col] != "Unknown"]
                   .groupby(col)["net_amount"].sum().sort_values(ascending=False))
        kpis[f"top_{label}"] = str(grouped.index[0])
        kpis[f"top_{label}_revenue"] = float(grouped.iloc[0])
        kpis[f"top_{label}_share_pct"] = 100 * float(grouped.iloc[0]) / revenue
    monthly = monthly_revenue(df)
    best = monthly.loc[monthly["revenue"].idxmax()]
    kpis["best_month"] = str(best["year_month"])
    kpis["best_month_revenue"] = float(best["revenue"])
    first_year = monthly[monthly["year_month"] < "2025-01"]["revenue"].sum()
    second_year = monthly[monthly["year_month"] >= "2025-01"]["revenue"].sum()
    kpis["revenue_2024"] = float(first_year)
    kpis["revenue_2025"] = float(second_year)
    kpis["yoy_growth_pct"] = (100 * (second_year - first_year) / first_year
                              if first_year else 0.0)
    return kpis


def monthly_revenue(df: pd.DataFrame) -> pd.DataFrame:
    completed = df[df["order_status"] == "Completed"]
    out = (completed.groupby("year_month")
           .agg(revenue=("net_amount", "sum"), orders=("order_id", "count"),
                units=("quantity", "sum"))
           .reset_index())
    out["aov"] = out["revenue"] / out["orders"]
    out["revenue_mom_pct"] = out["revenue"].pct_change() * 100
    return out


def dimension_summary(df: pd.DataFrame, col: str) -> pd.DataFrame:
    completed = df[df["order_status"] == "Completed"]
    total = completed["net_amount"].sum()
    out = (completed.groupby(col)
           .agg(revenue=("net_amount", "sum"), orders=("order_id", "count"),
                units=("quantity", "sum"),
                avg_discount_pct=("discount_pct", "mean"))
           .reset_index())
    out["aov"] = out["revenue"] / out["orders"]
    out["revenue_share_pct"] = 100 * out["revenue"] / total
    return out.sort_values("revenue", ascending=False).reset_index(drop=True)


def return_summary(df: pd.DataFrame) -> pd.DataFrame:
    out = (df.groupby("category")
           .agg(orders=("order_id", "count"),
                returned=("is_returned", "sum"),
                returned_value=("net_amount",
                                lambda s: s[df.loc[s.index, "is_returned"]].sum()))
           .reset_index())
    out["return_rate_pct"] = 100 * out["returned"] / out["orders"]
    return out.sort_values("return_rate_pct", ascending=False).reset_index(drop=True)


def discount_band_summary(df: pd.DataFrame) -> pd.DataFrame:
    completed = df[df["order_status"] == "Completed"].copy()
    completed["discount_band"] = pd.cut(
        completed["discount_pct"], bins=[-0.1, 0, 10, 20, 30, 70],
        labels=["0%", "1-10%", "11-20%", "21-30%", "31%+"])
    out = (completed.groupby("discount_band", observed=True)
           .agg(orders=("order_id", "count"), revenue=("net_amount", "sum"),
                aov=("net_amount", "mean"))
           .reset_index())
    out["order_share_pct"] = 100 * out["orders"] / out["orders"].sum()
    return out


# ---------------------------------------------------------------- charts
def _style_ax(ax, title: str, xlabel: str = "", ylabel: str = ""):
    ax.set_title(title, fontsize=13, fontweight="bold", color=NAVY, loc="left")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e5e7eb", linewidth=0.7)
    ax.set_axisbelow(True)


def _lakh_formatter():
    return mticker.FuncFormatter(lambda v, _: f"₹{v / 1e5:.0f}L")


def make_charts(df: pd.DataFrame) -> list[Path]:
    FIGURES.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    paths = []

    # 1. Monthly revenue trend.
    monthly = monthly_revenue(df)
    fig, ax = plt.subplots(figsize=(11, 4.6))
    x = pd.to_datetime(monthly["year_month"] + "-01")
    ax.fill_between(x, monthly["revenue"], color=TEAL, alpha=0.15)
    ax.plot(x, monthly["revenue"], color=TEAL, linewidth=2.4, marker="o",
            markersize=4)
    best = monthly.loc[monthly["revenue"].idxmax()]
    ax.annotate(f"Peak: {best['year_month']}\n{inr(best['revenue'])}",
                xy=(pd.Timestamp(best["year_month"] + "-01"), best["revenue"]),
                xytext=(-90, 18), textcoords="offset points",
                arrowprops=dict(arrowstyle="->", color=GREY),
                fontsize=9, color=NAVY)
    _style_ax(ax, "Monthly Revenue (Completed Orders)", ylabel="Revenue")
    ax.yaxis.set_major_locator(mticker.MultipleLocator(500_000))
    ax.yaxis.set_major_formatter(_lakh_formatter())
    fig.autofmt_xdate(rotation=0)
    fig.tight_layout()
    paths.append(FIGURES / "monthly_revenue_trend.png")
    fig.savefig(paths[-1], dpi=200, bbox_inches="tight")
    fig.savefig(paths[-1].with_suffix(".svg"), bbox_inches="tight")
    plt.close(fig)

    # 2. Revenue by category.
    cat = dimension_summary(df, "category")
    fig, ax = plt.subplots(figsize=(9, 4.8))
    bars = ax.barh(cat["category"][::-1], cat["revenue"][::-1],
                   color=PALETTE[:len(cat)][::-1], height=0.62)
    for bar, share in zip(bars, cat["revenue_share_pct"][::-1]):
        ax.text(bar.get_width() * 1.01, bar.get_y() + bar.get_height() / 2,
                f"{inr(bar.get_width())} ({share:.1f}%)", va="center", fontsize=9)
    ax.set_xlim(0, cat["revenue"].max() * 1.28)
    _style_ax(ax, "Revenue by Category", xlabel="Revenue")
    ax.xaxis.set_major_formatter(_lakh_formatter())
    ax.grid(axis="x", color="#e5e7eb", linewidth=0.7)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    paths.append(FIGURES / "revenue_by_category.png")
    fig.savefig(paths[-1], dpi=200, bbox_inches="tight")
    fig.savefig(paths[-1].with_suffix(".svg"), bbox_inches="tight")
    plt.close(fig)

    # 3. Top cities.
    city = dimension_summary(df, "city")
    city = city[city["city"] != "Unknown"].head(8)
    fig, ax = plt.subplots(figsize=(9, 4.8))
    bars = ax.bar(city["city"], city["revenue"], color=NAVY, width=0.62)
    bars[0].set_color(ORANGE)
    for bar, share in zip(bars, city["revenue_share_pct"]):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() * 1.015,
                f"{share:.1f}%", ha="center", fontsize=9)
    ax.set_ylim(0, city["revenue"].max() * 1.15)
    _style_ax(ax, "Revenue by City (Top Cities)", ylabel="Revenue")
    ax.yaxis.set_major_formatter(_lakh_formatter())
    plt.setp(ax.get_xticklabels(), rotation=25, ha="right")
    fig.tight_layout()
    paths.append(FIGURES / "revenue_by_city.png")
    fig.savefig(paths[-1], dpi=200, bbox_inches="tight")
    fig.savefig(paths[-1].with_suffix(".svg"), bbox_inches="tight")
    plt.close(fig)

    # 4. Payment methods.
    pay = dimension_summary(df, "payment_method")
    pay = pay[pay["payment_method"] != "Unknown"]
    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    wedges, _, autotexts = ax.pie(
        pay["revenue"], colors=PALETTE[:len(pay)], startangle=90,
        counterclock=False, wedgeprops=dict(width=0.46, edgecolor="white"),
        autopct=lambda p: f"{p:.1f}%" if p > 4 else "", pctdistance=0.82,
        textprops={"fontsize": 9})
    ax.legend(wedges,
              [f"{m} — {inr(r)}" for m, r in zip(pay["payment_method"],
                                                 pay["revenue"])],
              loc="center left", bbox_to_anchor=(0.92, 0.5), frameon=False)
    ax.set_title("Revenue Share by Payment Method", fontsize=13,
                 fontweight="bold", color=NAVY, loc="left")
    fig.tight_layout()
    paths.append(FIGURES / "payment_method_share.png")
    fig.savefig(paths[-1], dpi=200, bbox_inches="tight")
    fig.savefig(paths[-1].with_suffix(".svg"), bbox_inches="tight")
    plt.close(fig)

    # 5. Return rate by category.
    ret = return_summary(df)
    fig, ax = plt.subplots(figsize=(9, 4.6))
    bars = ax.bar(ret["category"], ret["return_rate_pct"], color="#c94f7c",
                  width=0.6)
    overall = 100 * df["is_returned"].mean()
    ax.axhline(overall, color=NAVY, linestyle="--", linewidth=1.4,
               label=f"Overall return rate ({overall:.1f}%)")
    for bar, rate in zip(bars, ret["return_rate_pct"]):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.15,
                f"{rate:.1f}%", ha="center", fontsize=9)
    ax.set_ylim(0, ret["return_rate_pct"].max() * 1.25)
    _style_ax(ax, "Return Rate by Category", ylabel="Returned orders (%)")
    ax.legend(frameon=False)
    plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
    fig.tight_layout()
    paths.append(FIGURES / "return_rate_by_category.png")
    fig.savefig(paths[-1], dpi=200, bbox_inches="tight")
    fig.savefig(paths[-1].with_suffix(".svg"), bbox_inches="tight")
    plt.close(fig)
    return paths


# ------------------------------------------------------------------ Excel
def make_excel(df: pd.DataFrame, kpis: dict) -> Path:
    REPORTS.mkdir(parents=True, exist_ok=True)
    path = REPORTS / "retail_sales_report.xlsx"
    wb = Workbook()
    header_fill = PatternFill("solid", fgColor="1F3A5F")
    header_font = Font(bold=True, color="FFFFFF")
    title_font = Font(bold=True, size=15, color="1F3A5F")
    money = '#,##0'
    pct = '0.0'

    def write_frame(ws, frame: pd.DataFrame, money_cols=(), pct_cols=()):
        for col_idx, col in enumerate(frame.columns, start=1):
            cell = ws.cell(row=1, column=col_idx, value=str(col))
            cell.fill, cell.font = header_fill, header_font
            cell.alignment = Alignment(horizontal="center", wrap_text=True)
        for row_idx, (_, row) in enumerate(frame.iterrows(), start=2):
            for col_idx, col in enumerate(frame.columns, start=1):
                value = row[col]
                if isinstance(value, (np.integer,)):
                    value = int(value)
                elif isinstance(value, (np.floating,)):
                    value = float(value)
                elif isinstance(value, (pd.Timestamp,)):
                    value = value.strftime("%Y-%m-%d")
                elif isinstance(value, (bool, np.bool_)):
                    value = bool(value)
                cell = ws.cell(row=row_idx, column=col_idx, value=value)
                if col in money_cols:
                    cell.number_format = money
                if col in pct_cols:
                    cell.number_format = pct
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for col_idx, col in enumerate(frame.columns, start=1):
            width = min(34, max(13, len(str(col)) + 4))
            ws.column_dimensions[get_column_letter(col_idx)].width = width

    ws = wb.active
    ws.title = "KPIs"
    ws["A1"] = "Retail Sales Data Cleaning & Analytics — KPI Summary"
    ws["A1"].font = title_font
    ws["A2"] = ("Synthetic dataset generated for portfolio demonstration. "
                f"Period: {kpis['date_from']} to {kpis['date_to']}. "
                "Revenue counts completed orders only.")
    ws.merge_cells("A2:F2")
    rows = [
        ("Total revenue (completed orders)", kpis["total_revenue"], money),
        ("Completed orders", kpis["completed_orders"], '#,##0'),
        ("Unique customers (excl. unknown)", kpis["unique_customers"], '#,##0'),
        ("Average order value (₹)", kpis["average_order_value"], money),
        ("Units sold", kpis["units_sold"], '#,##0'),
        ("Return rate (%)", kpis["return_rate_pct"], pct),
        ("Returned orders", kpis["returned_orders"], '#,##0'),
        ("Returned value (₹)", kpis["returned_value"], money),
        ("Cancelled orders", kpis["cancelled_orders"], '#,##0'),
        ("Average discount (%)", kpis["average_discount_pct"], pct),
        ("Top category", f"{kpis['top_category']} "
         f"({kpis['top_category_share_pct']:.1f}% of revenue)", None),
        ("Top city", f"{kpis['top_city']} "
         f"({kpis['top_city_share_pct']:.1f}% of revenue)", None),
        ("Top product", f"{kpis['top_product']} "
         f"({kpis['top_product_share_pct']:.1f}% of revenue)", None),
        ("Best month", f"{kpis['best_month']} ({inr(kpis['best_month_revenue'])})", None),
        ("Revenue 2024 (₹)", kpis["revenue_2024"], money),
        ("Revenue 2025 (₹)", kpis["revenue_2025"], money),
        ("YoY growth 2025 vs 2024 (%)", kpis["yoy_growth_pct"], pct),
    ]
    ws["A4"], ws["B4"] = "Metric", "Value"
    for cell in (ws["A4"], ws["B4"]):
        cell.fill, cell.font = header_fill, header_font
    for i, (label, value, fmt) in enumerate(rows, start=5):
        ws.cell(row=i, column=1, value=label)
        cell = ws.cell(row=i, column=2, value=value)
        if fmt:
            cell.number_format = fmt
    ws.column_dimensions["A"].width = 42
    ws.column_dimensions["B"].width = 46

    sheets = [
        ("Monthly", monthly_revenue(df), ("revenue", "aov"),
         ("revenue_mom_pct",)),
        ("Category", dimension_summary(df, "category"),
         ("revenue", "aov"), ("avg_discount_pct", "revenue_share_pct")),
        ("City", dimension_summary(df, "city"),
         ("revenue", "aov"), ("avg_discount_pct", "revenue_share_pct")),
        ("Product", dimension_summary(df, "product_name"),
         ("revenue", "aov"), ("avg_discount_pct", "revenue_share_pct")),
        ("Payment", dimension_summary(df, "payment_method"),
         ("revenue", "aov"), ("avg_discount_pct", "revenue_share_pct")),
        ("Segment", dimension_summary(df, "customer_segment"),
         ("revenue", "aov"), ("avg_discount_pct", "revenue_share_pct")),
        ("Returns", return_summary(df), ("returned_value",),
         ("return_rate_pct",)),
        ("Discount Bands", discount_band_summary(df).assign(
            discount_band=lambda d: d["discount_band"].astype(str)),
         ("revenue", "aov"), ("order_share_pct",)),
    ]
    for name, frame, money_cols, pct_cols in sheets:
        write_frame(wb.create_sheet(name), frame, money_cols, pct_cols)

    quality_path = REPORTS / "data_quality_report.json"
    if quality_path.exists():
        quality = json.loads(quality_path.read_text(encoding="utf-8"))
        steps = pd.DataFrame(quality["steps"])
        write_frame(wb.create_sheet("Data Quality"), steps)

    cleaned = df.copy()
    cleaned["order_date"] = cleaned["order_date"].dt.strftime("%Y-%m-%d")
    write_frame(wb.create_sheet("Cleaned Data"), cleaned,
                ("unit_price", "gross_amount", "discount_amount",
                 "net_amount", "revenue_recognised", "total_amount"),
                ("discount_pct",))
    wb.save(path)
    return path


# -------------------------------------------------------------------- SQL
def run_sql_queries(df: pd.DataFrame) -> list[Path]:
    """Run every query in sql/analysis_queries.sql against SQLite."""
    SQL_RESULTS.mkdir(parents=True, exist_ok=True)
    sql_text = (PROJECT_ROOT / "sql" / "analysis_queries.sql").read_text(
        encoding="utf-8")
    # Split on "-- Qn:" headers so each query gets a named result file.
    chunks, current_name, current_lines = [], None, []
    for line in sql_text.splitlines():
        if line.strip().startswith("-- Q"):
            if current_name:
                chunks.append((current_name, "\n".join(current_lines)))
            header = line.strip().lstrip("- ").strip()
            current_name = header.split(":", 1)[0].strip().lower().replace(" ", "_")
            current_lines = [line]
        elif current_name:
            current_lines.append(line)
    if current_name:
        chunks.append((current_name, "\n".join(current_lines)))

    db_path = REPORTS / "retail_sales.db"
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    try:
        sql_df = df.copy()
        sql_df["order_date"] = sql_df["order_date"].dt.strftime("%Y-%m-%d")
        for col in ["age_imputed", "total_mismatch_flag",
                    "is_completed", "is_returned"]:
            sql_df[col] = sql_df[col].astype(int)
        sql_df.to_sql("retail_sales", conn, index=False, if_exists="replace")
        written = []
        for name, query in chunks:
            result = pd.read_sql_query(query, conn)
            out = SQL_RESULTS / f"{name}.csv"
            result.to_csv(out, index=False)
            written.append(out)
    finally:
        conn.close()
    return written


# ------------------------------------------------------- summary + dashboard
def insights(df: pd.DataFrame, kpis: dict) -> list[str]:
    cat = dimension_summary(df, "category")
    city = dimension_summary(df, "city")
    city = city[city["city"] != "Unknown"]
    pay = dimension_summary(df, "payment_method")
    pay = pay[pay["payment_method"] != "Unknown"]
    seg = dimension_summary(df, "customer_segment")
    ret = return_summary(df)
    disc = discount_band_summary(df)
    monthly = monthly_revenue(df)
    top3_city_share = city.head(3)["revenue_share_pct"].sum()
    festive = monthly[monthly["year_month"].str[-2:].isin(["10", "11"])]
    festive_avg = festive["revenue"].mean()
    other_avg = monthly[~monthly["year_month"].str[-2:].isin(["10", "11"])]["revenue"].mean()
    worst_return = ret.iloc[0]
    best_aov_band = disc.loc[disc["aov"].idxmax()]
    return [
        f"Completed orders generated {inr(kpis['total_revenue'])} from "
        f"{kpis['completed_orders']:,} orders by {kpis['unique_customers']:,} "
        f"known customers; average order value is {inr(kpis['average_order_value'])}.",
        f"{kpis['top_category']} is the largest category with "
        f"{inr(kpis['top_category_revenue'])} "
        f"({kpis['top_category_share_pct']:.1f}% of revenue), followed by "
        f"{cat.iloc[1]['category']} at {cat.iloc[1]['revenue_share_pct']:.1f}%.",
        f"{kpis['top_city']} leads city revenue at "
        f"{kpis['top_city_share_pct']:.1f}%; the top three cities "
        f"({', '.join(city.head(3)['city'])}) together contribute "
        f"{top3_city_share:.1f}% of revenue.",
        f"{kpis['top_product']} is the single biggest product by revenue "
        f"({inr(kpis['top_product_revenue'])}, "
        f"{kpis['top_product_share_pct']:.1f}% of total).",
        f"Revenue grew {kpis['yoy_growth_pct']:.1f}% in 2025 versus 2024 "
        f"({inr(kpis['revenue_2025'])} vs {inr(kpis['revenue_2024'])}), with "
        f"{kpis['best_month']} the strongest month at "
        f"{inr(kpis['best_month_revenue'])}.",
        f"Festive months (October-November) average {inr(festive_avg)} per "
        f"month versus {inr(other_avg)} in other months "
        f"({100 * (festive_avg / other_avg - 1):.0f}% higher), so inventory "
        f"and campaigns should be planned around that peak.",
        f"{pay.iloc[0]['payment_method']} is the most-used payment method by "
        f"revenue ({100 * pay.iloc[0]['revenue'] / pay['revenue'].sum():.1f}% "
        f"of known-payment revenue), ahead of "
        f"{pay.iloc[1]['payment_method']} "
        f"({100 * pay.iloc[1]['revenue'] / pay['revenue'].sum():.1f}%).",
        f"Overall return rate is {kpis['return_rate_pct']:.1f}% "
        f"({kpis['returned_orders']:,} orders, {inr(kpis['returned_value'])}). "
        f"{worst_return['category']} has the highest category return rate at "
        f"{worst_return['return_rate_pct']:.1f}%, making it the first place to "
        f"investigate sizing/quality/description issues.",
        f"The {best_aov_band['discount_band']} discount band has the highest "
        f"average order value ({inr(best_aov_band['aov'])}), while the average "
        f"discount across completed orders is {kpis['average_discount_pct']:.1f}%.",
        f"{seg.iloc[0]['customer_segment']} customers contribute the most "
        f"revenue ({seg.iloc[0]['revenue_share_pct']:.1f}%) with an AOV of "
        f"{inr(seg.iloc[0]['aov'])}.",
    ]


def write_summary(df: pd.DataFrame, kpis: dict) -> Path:
    REPORTS.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Retail Sales — Key Findings",
        "",
        "> Synthetic dataset generated for portfolio demonstration; figures "
        "describe the generated data, not a real business.",
        "",
        "## Headline KPIs",
        "",
        f"- Period: {kpis['date_from']} to {kpis['date_to']}",
        f"- Total revenue (completed orders): **{inr(kpis['total_revenue'])}**",
        f"- Completed orders: **{kpis['completed_orders']:,}**",
        f"- Unique customers (excl. unknown): **{kpis['unique_customers']:,}**",
        f"- Average order value: **{inr(kpis['average_order_value'])}**",
        f"- Units sold: **{kpis['units_sold']:,}**",
        f"- Return rate: **{kpis['return_rate_pct']:.1f}%** "
        f"({kpis['returned_orders']:,} orders, {inr(kpis['returned_value'])})",
        f"- Top category / city / product: **{kpis['top_category']}** / "
        f"**{kpis['top_city']}** / **{kpis['top_product']}**",
        f"- Best month: **{kpis['best_month']}** "
        f"({inr(kpis['best_month_revenue'])})",
        "",
        "## Insights",
        "",
    ]
    lines += [f"{i}. {text}" for i, text in enumerate(insights(df, kpis), 1)]
    lines += [
        "",
        "## Files",
        "",
        "- Charts: `reports/figures/`",
        "- Excel workbook: `reports/retail_sales_report.xlsx`",
        "- SQL queries: `sql/analysis_queries.sql`; results in "
        "`reports/sql_results/`",
        "- Data-quality audit: `reports/data_quality_report.md`",
        "",
    ]
    path = REPORTS / "summary.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    (REPORTS / "kpis.json").write_text(json.dumps(kpis, indent=2),
                                       encoding="utf-8")
    return path


def make_dashboard(df: pd.DataFrame, kpis: dict) -> Path:
    assets = DOCS / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    for fig in list(FIGURES.glob("*.png")) + list(FIGURES.glob("*.svg")):
        shutil.copy2(fig, assets / fig.name)
    cards = [
        ("Total Revenue", inr(kpis["total_revenue"]), "completed orders"),
        ("Completed Orders", f"{kpis['completed_orders']:,}",
         f"{kpis['date_from']} to {kpis['date_to']}"),
        ("Unique Customers", f"{kpis['unique_customers']:,}",
         "excluding unknown"),
        ("Avg Order Value", inr(kpis["average_order_value"]), "per order"),
        ("Return Rate", f"{kpis['return_rate_pct']:.1f}%",
         f"{kpis['returned_orders']:,} returned orders"),
        ("Top Category", kpis["top_category"],
         f"{kpis['top_category_share_pct']:.1f}% of revenue"),
        ("Top City", kpis["top_city"],
         f"{kpis['top_city_share_pct']:.1f}% of revenue"),
        ("Best Month", kpis["best_month"], inr(kpis["best_month_revenue"])),
    ]
    card_html = "\n".join(
        f'<div class="card"><div class="label">{label}</div>'
        f'<div class="value">{value}</div><div class="sub">{sub}</div></div>'
        for label, value, sub in cards)
    insight_html = "\n".join(f"<li>{t}</li>" for t in insights(df, kpis))
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Retail Sales Data Cleaning &amp; Analytics — Dashboard</title>
<style>
  :root {{ --navy:#1f3a5f; --teal:#0e7c7b; --orange:#e8833a; --bg:#f4f6f9;
           --card:#ffffff; --text:#1f2937; --muted:#6b7280; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
          background:var(--bg); color:var(--text); }}
  header {{ background:linear-gradient(120deg,var(--navy),var(--teal));
            color:#fff; padding:2.4rem 1.2rem 2rem; }}
  header h1 {{ margin:0 0 .4rem; font-size:clamp(1.5rem,3.4vw,2.3rem); }}
  header p {{ margin:.2rem 0; opacity:.92; max-width:62rem; }}
  header a {{ color:#ffd9b3; }}
  main {{ max-width:72rem; margin:0 auto; padding:1.4rem 1.2rem 3rem; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
           gap:1rem; margin:-2.6rem 0 1.6rem; position:relative; }}
  .card {{ background:var(--card); border-radius:12px; padding:1rem;
           box-shadow:0 4px 16px rgba(31,58,95,.12); }}
  .label {{ font-size:.72rem; letter-spacing:.06em; text-transform:uppercase;
            color:var(--muted); font-weight:700; }}
  .value {{ font-size:1.45rem; font-weight:800; color:var(--navy);
            margin:.25rem 0 .1rem; word-break:break-word; }}
  .sub {{ font-size:.82rem; color:var(--muted); }}
  section {{ background:var(--card); border-radius:12px; padding:1.2rem;
             margin-bottom:1.2rem; box-shadow:0 2px 10px rgba(31,58,95,.08); }}
  h2 {{ color:var(--navy); margin-top:0; }}
  img {{ width:100%; height:auto; border-radius:8px; }}
  .two {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(300px,1fr));
          gap:1.2rem; }}
  li {{ margin-bottom:.55rem; line-height:1.5; }}
  footer {{ text-align:center; color:var(--muted); padding:1.4rem; font-size:.9rem; }}
  footer a {{ color:var(--teal); }}
</style>
</head>
<body>
<header>
  <h1>Retail Sales Data Cleaning &amp; Analytics</h1>
  <p>End-to-end Python + SQL analytics project: a messy synthetic retail
     dataset is cleaned with auditable rules, analysed for revenue, category,
     city, payment and returns insights, and reported here.</p>
  <p><strong>Note:</strong> the dataset is synthetic and generated for
     portfolio demonstration; it does not describe a real business.</p>
  <p>By <a href="https://www.linkedin.com/in/lokeshvarma73/">Lokeshvarma
     Yallamraju</a> · <a href="#">GitHub repository</a>
     <!-- TODO: replace # with the published repository URL --></p>
</header>
<main>
  <div class="grid">
{card_html}
  </div>
  <section>
    <h2>Key Insights</h2>
    <ol>
{insight_html}
    </ol>
  </section>
  <section>
    <h2>Revenue Trend</h2>
    <img src="assets/monthly_revenue_trend.svg" alt="Monthly revenue trend chart">
  </section>
  <div class="two">
    <section><h2>By Category</h2>
      <img src="assets/revenue_by_category.svg" alt="Revenue by category chart"></section>
    <section><h2>By City</h2>
      <img src="assets/revenue_by_city.svg" alt="Revenue by city chart"></section>
    <section><h2>Payment Methods</h2>
      <img src="assets/payment_method_share.svg" alt="Payment method share chart"></section>
    <section><h2>Returns</h2>
      <img src="assets/return_rate_by_category.svg" alt="Return rate by category chart"></section>
  </div>
  <section>
    <h2>How It Was Built</h2>
    <p>Python (Pandas, NumPy, Matplotlib) for generation, cleaning and
       analysis; SQLite + SQL for the query layer; OpenPyXL for the Excel
       report; this page is a static dashboard suitable for GitHub Pages.
       Cleaning rules and before/after counts are documented in the
       repository README and data-quality report.</p>
  </section>
</main>
<footer>Built by Lokeshvarma Yallamraju ·
  <a href="https://www.linkedin.com/in/lokeshvarma73/">LinkedIn</a></footer>
</body>
</html>
"""
    path = DOCS / "index.html"
    path.write_text(html, encoding="utf-8")
    return path


def main() -> dict:
    df = load_clean()
    kpis = compute_kpis(df)
    charts = make_charts(df)
    excel = make_excel(df, kpis)
    sql_files = run_sql_queries(df)
    summary = write_summary(df, kpis)
    dashboard = make_dashboard(df, kpis)
    print(f"KPIs: revenue {inr(kpis['total_revenue'])}, "
          f"orders {kpis['completed_orders']:,}, "
          f"AOV {inr(kpis['average_order_value'])}, "
          f"return rate {kpis['return_rate_pct']:.1f}%")
    print(f"Charts: {len(charts)} | Excel: {excel.name} | "
          f"SQL result files: {len(sql_files)} | Summary: {summary.name} | "
          f"Dashboard: {dashboard}")
    return kpis


if __name__ == "__main__":
    main()
