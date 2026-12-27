"""Generate a reproducible, synthetic-but-realistic *messy* retail dataset.

The data is entirely synthetic (seeded) and is only meant to demonstrate
data-cleaning and analytics skills. It does not describe any real company
or real customers.

Messiness deliberately injected:
- exact duplicate rows and duplicate order IDs
- missing values (customer, city, payment method, discount, age, ...)
- inconsistent spellings / casing for city, category, payment method,
  status, channel, customer segment and gender
- currency symbols (₹ / Rs.), thousand separators and stray spaces in amounts
- mixed date formats (ISO, DD/MM/YYYY, DD-Mon-YYYY, DD.MM.YYYY)
- invalid quantities (0 / negative), negative prices, impossible discounts
- extreme price outliers and impossible customer ages
- returns and cancellations recorded through the status field
- leading/trailing whitespace in text fields
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_PATH = PROJECT_ROOT / "data" / "raw" / "retail_sales_raw.csv"

SEED = 42
N_ORDERS = 6_000

CATALOG = {
    "Electronics": [
        ("Wireless Earbuds", 1499, 4999),
        ("Smartphone", 9999, 54999),
        ("Laptop", 32990, 89990),
        ("Smart Watch", 2999, 14999),
        ("Bluetooth Speaker", 1299, 7999),
    ],
    "Clothing": [
        ("Cotton T-Shirt", 499, 1499),
        ("Denim Jeans", 1199, 3499),
        ("Running Shoes", 1799, 5999),
        ("Formal Shirt", 899, 2499),
        ("Winter Jacket", 1999, 5999),
    ],
    "Home & Kitchen": [
        ("Air Fryer", 3999, 11999),
        ("Mixer Grinder", 2499, 7999),
        ("Non-Stick Cookware Set", 1499, 5999),
        ("LED Table Lamp", 699, 2499),
        ("Bedsheet Set", 799, 2999),
    ],
    "Beauty": [
        ("Vitamin C Serum", 399, 1299),
        ("Matte Lipstick", 299, 999),
        ("Hair Dryer", 999, 3499),
        ("Moisturiser", 349, 1199),
        ("Perfume", 899, 3999),
    ],
    "Sports": [
        ("Yoga Mat", 499, 1799),
        ("Dumbbell Set", 999, 4999),
        ("Cricket Bat", 1499, 8999),
        ("Fitness Band", 1499, 4999),
        ("Water Bottle", 299, 999),
    ],
    "Grocery": [
        ("Organic Honey 500g", 249, 599),
        ("Basmati Rice 5kg", 399, 899),
        ("Cold-Pressed Oil 1L", 299, 649),
        ("Almonds 500g", 449, 999),
        ("Green Tea 100 Bags", 199, 499),
    ],
}

# Weighted so a few cities dominate, as in real retail data.
CITIES = [
    "Hyderabad", "Bengaluru", "Chennai", "Mumbai",
    "Delhi", "Pune", "Kolkata", "Ahmedabad",
]
CITY_WEIGHTS = [0.22, 0.20, 0.14, 0.14, 0.12, 0.08, 0.06, 0.04]

CITY_VARIANTS = {
    "Hyderabad": ["Hyderabad", "HYDERABAD", "hyd", " Hyderabad ", "Hyderbad"],
    "Bengaluru": ["Bengaluru", "Bangalore", "BENGALURU", "banglore", " Bengaluru"],
    "Chennai": ["Chennai", "CHENNAI", "chennai ", "Madras"],
    "Mumbai": ["Mumbai", "MUMBAI", "Bombay", " mumbai"],
    "Delhi": ["Delhi", "DELHI", "New Delhi", "delhi "],
    "Pune": ["Pune", "PUNE", "pune ", "Poona"],
    "Kolkata": ["Kolkata", "KOLKATA", "Calcutta", "kolkata"],
    "Ahmedabad": ["Ahmedabad", "AHMEDABAD", "ahmedabad ", "Ahemdabad"],
}

CATEGORY_VARIANTS = {
    "Electronics": ["Electronics", "electronics", "ELECTRONICS", "Electronic"],
    "Clothing": ["Clothing", "clothing", "Apparel", "CLOTHING"],
    "Home & Kitchen": ["Home & Kitchen", "home and kitchen", "Home&Kitchen", "HOME & KITCHEN"],
    "Beauty": ["Beauty", "beauty", "Beauty & Personal Care", "BEAUTY"],
    "Sports": ["Sports", "sports", "Sports & Fitness", "SPORTS"],
    "Grocery": ["Grocery", "grocery", "Groceries", "GROCERY"],
}

PAYMENT_VARIANTS = {
    "UPI": ["UPI", "upi", "Upi", "UPI Payment"],
    "Credit Card": ["Credit Card", "credit card", "CC", "CreditCard"],
    "Debit Card": ["Debit Card", "debit card", "DC", "DebitCard"],
    "Cash on Delivery": ["Cash on Delivery", "COD", "cash on delivery", "Cash"],
    "Net Banking": ["Net Banking", "netbanking", "NetBanking", "Internet Banking"],
}
PAYMENT_WEIGHTS = [0.42, 0.20, 0.15, 0.15, 0.08]

STATUS_VARIANTS = {
    "Completed": ["Completed", "completed", "Delivered", "COMPLETED", "Success"],
    "Returned": ["Returned", "returned", "Return", "RETURNED"],
    "Cancelled": ["Cancelled", "cancelled", "Canceled", "CANCELLED"],
}

SEGMENT_VARIANTS = {
    "New": ["New", "new", "NEW"],
    "Regular": ["Regular", "regular", "REGULAR"],
    "Premium": ["Premium", "premium", "PREMIUM", "Gold"],
}

CHANNEL_VARIANTS = {
    "Online": ["Online", "online", "ONLINE", "E-commerce"],
    "Store": ["Store", "store", "Offline", "STORE"],
}

GENDER_VARIANTS = {
    "Male": ["Male", "male", "M", "MALE"],
    "Female": ["Female", "female", "F", "FEMALE"],
    "Other": ["Other", "other", "O"],
}


def _messy(rng: np.random.Generator, value: str, variants: dict) -> str:
    return str(rng.choice(variants[value]))


def generate_raw(n_orders: int = N_ORDERS, seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)

    # --- clean backbone -------------------------------------------------
    start = pd.Timestamp("2024-01-01")
    # 24 months with mild growth + festive (Oct/Nov) seasonality.
    months = pd.period_range("2024-01", periods=24, freq="M")
    month_weights = np.array(
        [1 + 0.012 * i + (0.55 if m.month in (10, 11) else 0.18 if m.month == 12 else 0)
         for i, m in enumerate(months)],
        dtype=float,
    )
    month_weights /= month_weights.sum()
    chosen_months = rng.choice(months, size=n_orders, p=month_weights)
    days = np.array([rng.integers(1, m.days_in_month + 1) for m in chosen_months])
    order_dates = pd.to_datetime(
        [f"{m.year}-{m.month:02d}-{d:02d}" for m, d in zip(chosen_months, days)]
    )

    categories = list(CATALOG)
    category = rng.choice(categories, size=n_orders,
                          p=[0.18, 0.22, 0.17, 0.14, 0.13, 0.16])
    # High-ticket items (laptops, phones) sell in lower volumes.
    product_weights = {
        "Electronics": [0.34, 0.26, 0.07, 0.19, 0.14],
        "Clothing": [0.30, 0.24, 0.18, 0.18, 0.10],
        "Home & Kitchen": [0.16, 0.22, 0.24, 0.18, 0.20],
        "Beauty": [0.26, 0.24, 0.14, 0.22, 0.14],
        "Sports": [0.28, 0.18, 0.14, 0.18, 0.22],
        "Grocery": [0.20, 0.24, 0.20, 0.16, 0.20],
    }
    product, unit_price = [], []
    for cat in category:
        idx = rng.choice(len(CATALOG[cat]), p=product_weights[cat])
        name, low, high = CATALOG[cat][idx]
        product.append(name)
        # log-normal-ish spread inside the product's price band
        price = np.exp(rng.uniform(np.log(low), np.log(high)))
        unit_price.append(round(float(price), 2))
    unit_price = np.array(unit_price)

    quantity = rng.choice([1, 2, 3, 4, 5], size=n_orders,
                          p=[0.52, 0.26, 0.12, 0.06, 0.04])
    discount_pct = np.round(
        rng.choice([0, 5, 10, 15, 20, 25, 30, 40], size=n_orders,
                   p=[0.22, 0.16, 0.22, 0.14, 0.12, 0.07, 0.05, 0.02])
        + rng.normal(0, 1.2, n_orders), 1,
    ).clip(0, 45)

    customer_pool = [f"CUST-{i:04d}" for i in range(1, 1801)]
    # A minority of repeat customers place many orders.
    cust_weights = np.concatenate([np.full(300, 4.0), np.full(1500, 1.0)])
    cust_weights /= cust_weights.sum()
    customer_id = rng.choice(customer_pool, size=n_orders, p=cust_weights)
    segment = rng.choice(["New", "Regular", "Premium"], size=n_orders,
                         p=[0.28, 0.52, 0.20])
    age = np.clip(rng.normal(36, 11, n_orders), 18, 72).round().astype(float)
    gender = rng.choice(["Male", "Female", "Other"], size=n_orders,
                        p=[0.52, 0.46, 0.02])
    city = rng.choice(CITIES, size=n_orders, p=CITY_WEIGHTS)
    payment = rng.choice(list(PAYMENT_VARIANTS), size=n_orders, p=PAYMENT_WEIGHTS)
    channel = rng.choice(["Online", "Store"], size=n_orders, p=[0.68, 0.32])
    status = rng.choice(["Completed", "Returned", "Cancelled"], size=n_orders,
                        p=[0.915, 0.06, 0.025])

    total = np.round(quantity * unit_price * (1 - discount_pct / 100), 2)

    df = pd.DataFrame({
        "order_id": [f"ORD-{100001 + i}" for i in range(n_orders)],
        "order_date": order_dates,
        "customer_id": customer_id,
        "customer_segment": segment,
        "customer_age": age,
        "gender": gender,
        "city": city,
        "category": category,
        "product_name": product,
        "quantity": quantity.astype(float),
        "unit_price": unit_price,
        "discount_pct": discount_pct,
        "total_amount": total,
        "payment_method": payment,
        "sales_channel": channel,
        "order_status": status,
    })

    # --- inject messiness ----------------------------------------------
    df["city"] = [_messy(rng, c, CITY_VARIANTS) for c in df["city"]]
    df["category"] = [_messy(rng, c, CATEGORY_VARIANTS) for c in df["category"]]
    df["payment_method"] = [_messy(rng, p, PAYMENT_VARIANTS) for p in df["payment_method"]]
    df["order_status"] = [_messy(rng, s, STATUS_VARIANTS) for s in df["order_status"]]
    df["customer_segment"] = [_messy(rng, s, SEGMENT_VARIANTS) for s in df["customer_segment"]]
    df["sales_channel"] = [_messy(rng, c, CHANNEL_VARIANTS) for c in df["sales_channel"]]
    df["gender"] = [_messy(rng, g, GENDER_VARIANTS) for g in df["gender"]]
    df["product_name"] = [
        rng.choice([p, p.lower(), p.upper(), f" {p} "]) for p in df["product_name"]
    ]

    # Mixed date formats.
    date_formats = ["%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y", "%d.%m.%Y"]
    df["order_date"] = [
        d.strftime(rng.choice(date_formats, p=[0.45, 0.25, 0.20, 0.10]))
        for d in df["order_date"]
    ]

    # Currency-formatted amounts.
    def money(v: float) -> str:
        style = rng.choice(["plain", "rupee", "rs", "spaced"],
                           p=[0.4, 0.3, 0.15, 0.15])
        if style == "rupee":
            return f"₹{v:,.2f}"
        if style == "rs":
            return f"Rs. {v:,.2f}"
        if style == "spaced":
            return f" {v:,.2f} "
        return f"{v:.2f}"

    df["total_amount"] = [money(v) for v in df["total_amount"]]
    df["unit_price"] = [
        f"₹{v:,.2f}" if rng.random() < 0.35 else v for v in df["unit_price"]
    ]
    df["quantity"] = [
        f"{int(q)} pcs" if rng.random() < 0.06 else q for q in df["quantity"]
    ]
    df["discount_pct"] = [
        f"{d}%" if rng.random() < 0.25 else d for d in df["discount_pct"]
    ]

    # A few totals that do not match qty * price * (1 - discount).
    mismatch_idx = rng.choice(df.index, size=90, replace=False)
    for i in mismatch_idx:
        df.at[i, "total_amount"] = money(round(rng.uniform(99, 9999), 2))

    # Invalid values.
    def corrupt(column, n, values):
        idx = rng.choice(df.index, size=n, replace=False)
        for j, i in enumerate(idx):
            df.at[i, column] = values[j % len(values)]

    corrupt("quantity", 45, [0, -1, -3, "two", ""])
    corrupt("unit_price", 30, [-499, 0, "N/A", "free"])
    corrupt("discount_pct", 35, [110, -10, 150, "high"])
    corrupt("customer_age", 40, [999, -5, 12, 150])
    # Extreme price outliers (data-entry style errors).
    outlier_idx = rng.choice(df.index, size=35, replace=False)
    for i in outlier_idx:
        df.at[i, "unit_price"] = round(rng.uniform(250_000, 900_000), 2)
    corrupt("order_date", 18, ["31/02/2024", "not-a-date", "2024-13-01", ""])

    # Missing values.
    for column, frac in [
        ("customer_id", 0.02), ("city", 0.025), ("payment_method", 0.02),
        ("customer_segment", 0.015), ("discount_pct", 0.03),
        ("customer_age", 0.04), ("gender", 0.015), ("sales_channel", 0.01),
    ]:
        idx = rng.choice(df.index, size=int(frac * len(df)), replace=False)
        df[column] = df[column].astype(object)
        df.loc[idx, column] = rng.choice([np.nan, "", "NA", "null", "-"])

    # Duplicates: exact copies + repeated order IDs with a tweaked field.
    exact_dupes = df.sample(n=170, random_state=seed)
    id_dupes = df.sample(n=80, random_state=seed + 1).copy()
    id_dupes["payment_method"] = rng.choice(["UPI", "COD", "credit card"],
                                            size=len(id_dupes))
    df = pd.concat([df, exact_dupes, id_dupes], ignore_index=True)
    df = df.sample(frac=1.0, random_state=seed).reset_index(drop=True)
    return df


def main() -> Path:
    RAW_PATH.parent.mkdir(parents=True, exist_ok=True)
    df = generate_raw()
    df.to_csv(RAW_PATH, index=False)
    print(f"Raw dataset written: {RAW_PATH} ({len(df):,} rows)")
    return RAW_PATH


if __name__ == "__main__":
    main()
