# Retail Sales Data Cleaning & Analytics


**Live dashboard:** [lokesh-varma73.github.io/retail-sales-data-cleaning-analytics/](https://lokesh-varma73.github.io/retail-sales-data-cleaning-analytics/)  
**Repository:** [github.com/Lokesh-Varma73/retail-sales-data-cleaning-analytics](https://github.com/Lokesh-Varma73/retail-sales-data-cleaning-analytics)

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![Pandas](https://img.shields.io/badge/Pandas-data%20cleaning-150458)
![SQL](https://img.shields.io/badge/SQL-SQLite-003B57)
![Excel](https://img.shields.io/badge/Excel-OpenPyXL-217346)
![License](https://img.shields.io/badge/License-MIT-green)

An end-to-end data analytics project that takes a deliberately messy retail
transactions dataset, cleans it with documented and auditable rules, and
turns it into KPIs, charts, SQL analysis, an Excel report and a static
dashboard suitable for GitHub Pages.

**Author:** Lokeshvarma Yallamraju ·
[LinkedIn](https://www.linkedin.com/in/lokeshvarma73/)

> **Synthetic data disclosure:** the dataset in this repository is generated
> with a fixed random seed (`src/generate_data.py`) purely to demonstrate
> data-cleaning and analytics skills. It does **not** describe any real
> company or real customers. Every figure below describes the generated
> data, not a real business.

---

## Overview

Raw retail data is rarely analysis-ready. This project simulates that reality
— duplicates, missing values, inconsistent spellings, currency symbols in
amounts, mixed date formats, invalid quantities and prices, extreme
outliers, returns and cancellations — and then cleans it properly before
answering business questions with Python, SQL and Excel.

**Headline results (completed orders only, Jan 2024 – Dec 2025):**

| KPI | Value |
|---|---:|
| Total revenue | **₹3.33 crore** |
| Completed orders | **5,331** |
| Unique customers (excl. unknown) | **1,618** |
| Average order value | **₹6,244** |
| Units sold | **9,767** |
| Return rate | **6.4%** (372 orders, ₹22.85 lakh) |
| Top category | **Electronics** (59.7% of revenue) |
| Top city | **Hyderabad** (20.1% of revenue) |
| Top product | **Smartphone** (29.4% of revenue) |
| Best month | **2025-11** (₹26.44 lakh) |
| Revenue growth 2025 vs 2024 | **+17.2%** |

## Business Questions

1. How much revenue do completed orders generate, and how is it trending
   month to month?
2. Which categories, products and cities drive revenue?
3. How do customers pay, and which customer segments matter most?
4. Where are returns concentrated, and what do they cost?
5. Does deeper discounting lift average order value?

## Dataset

- **Raw:** `data/raw/retail_sales_raw.csv` — 6,250 rows × 16 columns.
- **Cleaned:** `data/processed/retail_sales_cleaned.csv` — 5,849 rows,
  with derived date fields and recomputed money columns.
- **Period:** 1 Jan 2024 – 31 Dec 2025 (24 months, with growth and festive
  October–November seasonality built in).
- **Fields:** order ID/date, customer ID/segment/age/gender, city, category,
  product, quantity, unit price, discount %, total amount, payment method,
  sales channel, order status (Completed / Returned / Cancelled).
- **Messiness injected on purpose:** exact duplicate rows and duplicate
  order IDs; missing values; spelling/casing variants (`hyd`, `Bangalore`,
  `COD`, `Delivered`); `₹`/`Rs.` symbols, thousand separators and stray
  spaces in amounts; four date formats (ISO, DD/MM/YYYY, DD-Mon-YYYY,
  DD.MM.YYYY); zero/negative quantities; negative and `N/A` prices;
  impossible discounts and ages; extreme price outliers; raw totals that
  disagree with quantity × price × (1 − discount).

## Data Cleaning

Cleaning is implemented in `src/clean_data.py`; every step records how many
rows it removed in `reports/data_quality_report.md` (and `.json`), so the
process is auditable rather than a black box.

| Step | Rows removed |
|---|---:|
| Drop missing/unparseable `order_date` | 18 |
| Drop exact duplicate rows | 200 |
| Drop duplicate `order_id` rows (keep first) | 50 |
| Drop missing/non-positive quantity | 45 |
| Drop missing/non-positive unit price | 30 |
| Drop discount outside 0–70% | 26 |
| Remove per-product price outliers (Q3 + 3×IQR) | 32 |
| **Total removed** | **401 of 6,250 (6.4%)** |

Key decisions, and why:

- **Standardise, don't guess:** known variants map to one canonical value
  (`hyd`/`Hyderbad` → Hyderabad, `COD` → Cash on Delivery,
  `Delivered` → Completed, `Gold` → Premium, …).
- **Returns come from `order_status`, never from negative quantity** — so
  negative-quantity rows are treated as data-entry errors and dropped.
- **Outliers are judged within each product** (Q3 + 3×IQR), so laptops are
  not flagged just for costing more than groceries.
- **Missing values are kept visible:** missing city/payment/segment/channel/
  gender become `Unknown` (excluded from that dimension's ranking) instead
  of dropping otherwise-valid orders; missing discount is treated as 0%;
  impossible ages are median-imputed (270 rows, median 36) with an
  `age_imputed` flag; 117 rows have an unknown customer and are excluded
  from customer counts.
- **Revenue is recomputed, never trusted:** `net_amount = quantity ×
  unit_price × (1 − discount_pct/100)`. 249 raw totals disagreed with the
  recomputed amount and are flagged in `total_mismatch_flag`. Only
  **Completed** orders recognise revenue; Returned/Cancelled orders
  contribute ₹0 revenue.

## Tools & Skills Demonstrated

- **Python:** Pandas, NumPy (generation, cleaning, aggregation)
- **Visualisation:** Matplotlib (5 publication-style charts)
- **SQL:** SQLite — 10 analytical queries with CTEs and window functions
  (`LAG` for month-on-month growth, `SUM() OVER ()` for revenue share)
- **Excel:** OpenPyXL — formatted multi-sheet workbook with KPI sheet,
  filters, freeze panes and number formats
- **Reporting:** Jupyter notebook with narrative + executed outputs,
  Markdown summary, static HTML dashboard (GitHub Pages-ready)
- **Engineering practice:** modular `src/` package, single-command pipeline,
  unit tests (`unittest`), reproducible seeded data, `.gitignore`, MIT licence

## Project Structure

```text
retail-sales-data-cleaning-analytics/
├── README.md
├── LICENSE
├── requirements.txt
├── data/
│   ├── raw/retail_sales_raw.csv            # messy synthetic source data
│   └── processed/retail_sales_cleaned.csv  # cleaned, analysis-ready data
├── src/
│   ├── generate_data.py   # seeded synthetic messy-data generator
│   ├── clean_data.py      # documented cleaning rules + quality report
│   ├── analysis.py        # KPIs, charts, Excel, SQL runner, dashboard
│   └── run_pipeline.py    # regenerates everything end-to-end
├── notebooks/
│   └── retail_sales_analysis.ipynb         # narrative analysis (executed)
├── sql/
│   └── analysis_queries.sql                # 10 SQLite queries
├── reports/
│   ├── summary.md                          # key findings
│   ├── data_quality_report.md / .json      # cleaning audit trail
│   ├── kpis.json
│   ├── retail_sales_report.xlsx            # formatted Excel workbook
│   ├── figures/                            # 5 Matplotlib charts (PNG)
│   └── sql_results/                        # one CSV per SQL query (q1–q10)
├── docs/
│   ├── index.html                          # GitHub Pages dashboard
│   └── assets/                             # chart images used by dashboard
└── tests/
    └── test_clean_data.py                  # unit tests for cleaning logic
```

## How to Run

```bash
git clone https://github.com/Lokesh-Varma73/retail-sales-data-cleaning-analytics.git
cd retail-sales-data-cleaning-analytics
pip install -r requirements.txt

# Regenerate data, cleaning, charts, Excel, SQL results and dashboard:
python -m src.run_pipeline

# Run the unit tests:
python -m unittest discover -s tests -v
```

Individual stages can also be run on their own:

```bash
python -m src.generate_data   # only regenerate the messy raw CSV
python -m src.clean_data      # only clean it + write the quality report
python -m src.analysis        # only KPIs/charts/Excel/SQL/dashboard
```

The notebook (`notebooks/retail_sales_analysis.ipynb`) can be opened in
Jupyter/VS Code; it reads the cleaned CSV and the shared `src/` modules.

## Key Findings

1. Completed orders generated **₹3.33 crore** from **5,331 orders** by
   **1,618 known customers**; average order value is **₹6,244**.
2. **Electronics** dominates revenue with ₹1.99 crore (**59.7%**), followed
   by Home & Kitchen (15.6%) and Clothing (11.8%). **Smartphone** alone is
   **29.4%** of total revenue, a concentration risk worth noting.
3. **Hyderabad** leads city revenue (**20.1%**); Hyderabad, Chennai and
   Bengaluru together contribute **54.6%** of revenue.
4. Revenue grew **17.2%** in 2025 vs 2024 (₹1.80 crore vs ₹1.53 crore),
   peaking in **2025-11** at **₹26.44 lakh**. Festive October–November
   months average **₹20.40 lakh** versus **₹12.56 lakh** in other months
   (**62% higher**) — inventory and campaigns should be planned around
   that peak.
5. **UPI** is the dominant payment method (**43.7%** of known-payment
   revenue), ahead of Credit Card (18.5%).
6. Overall return rate is **6.4%** (372 orders, ₹22.85 lakh). **Sports**
   has the highest category return rate (**7.9%**) — the first place to
   investigate sizing, quality or product-description issues.
7. The **1–10% discount band** has the highest average order value
   (**₹6,994**); the average discount across completed orders is **11.2%**.
   Deeper discounts do not obviously lift order value in this data.
8. **Regular** customers contribute the most revenue (**51.5%**) with an
   AOV of ₹6,373.
9. Data quality mattered: **401 of 6,250 raw rows (6.4%)** were duplicates,
   invalid or extreme outliers, and **249 raw totals** disagreed with the
   recomputed amount. Analysing the raw file directly would have distorted
   every KPI.

Full findings: [`reports/summary.md`](reports/summary.md) ·
Cleaning audit: [`reports/data_quality_report.md`](reports/data_quality_report.md)

## Charts

![Monthly revenue trend](reports/figures/monthly_revenue_trend.svg)

![Revenue by category](reports/figures/revenue_by_category.svg)

![Revenue by city](reports/figures/revenue_by_city.svg)

![Payment method share](reports/figures/payment_method_share.svg)

![Return rate by category](reports/figures/return_rate_by_category.svg)

## SQL Analysis

`sql/analysis_queries.sql` contains 10 queries run against an SQLite
database built from the cleaned data; results are saved to
`reports/sql_results/q1.csv` … `q10.csv`:

1. Monthly revenue trend with month-on-month growth (`LAG` window function)
2. Revenue by category with share of total (`SUM() OVER ()`)
3. Top 10 products by revenue
4. City performance (revenue, customers, AOV, share)
5. Payment-method mix
6. Returns analysis by category
7. Customer-segment performance
8. Top 10 customers by lifetime spend
9. Discount band vs average order value
10. Sales channel × weekday pattern

## Excel Report & Dashboard

- **Excel:** `reports/retail_sales_report.xlsx` — KPI summary sheet plus
  Monthly, Category, City, Product, Payment, Segment, Returns,
  Discount Bands, Data Quality and full Cleaned Data sheets, formatted with
  headers, filters, freeze panes and number formats.
- **Dashboard:** `docs/index.html` is a self-contained static dashboard
  (KPI cards, insights, charts; no external CDN dependencies) designed for
  **GitHub Pages**: publish the repository, then enable
  *Settings → Pages → Deploy from a branch → `main` / `/docs`*.
  Chart images live under `docs/assets/` because Pages serves only the
  `/docs` folder. Remember to replace the placeholder repository link in
  the dashboard header with the real repo URL after publishing.

## Limitations

- **Synthetic data:** seasonality, city mix, prices and return rates were
  designed in, so the findings demonstrate method, not market truth. Do not
  quote them as real business results.
- No cost/margin data, so profitability cannot be analysed; no marketing
  spend, so campaign ROI is out of scope.
- Missing discounts are assumed to be 0% and ages are median-imputed; both
  choices are documented and flagged, but they are still assumptions.
- One row = one product per order; basket-level analysis is not possible.

## Future Improvements

- RFM customer segmentation and cohort/retention analysis
- Price and discount-elasticity modelling; return-rate prediction
- Automated data-quality checks (schema/range assertions) in the pipeline
- Scheduled refresh with new monthly data and a BI-tool version
  (Power BI / Tableau) of the dashboard
- Margin analysis if cost data becomes available

## Author

**Lokeshvarma Yallamraju** — B.Tech Information Technology (2025) ·
Python · SQL · Data Analysis · Web Development

- LinkedIn: https://www.linkedin.com/in/lokeshvarma73/
- GitHub: [github.com/Lokesh-Varma73](https://github.com/Lokesh-Varma73)

## Licence

MIT — see [`LICENSE`](LICENSE).
