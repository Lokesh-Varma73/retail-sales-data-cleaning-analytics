# Data Quality Report

- Rows in raw data: **6,250**
- Rows after cleaning: **5,849**
- Rows removed: **401**
- Ages median-imputed (36): 270
- Rows where the raw total disagreed with the recomputed net amount: 249
- Rows with unknown customer: 117

| Step | Rows before | Rows after | Removed | Note |
|---|---:|---:|---:|---|
| Drop rows with missing/unparseable order_date | 6,250 | 6,232 | 18 |  |
| Drop exact duplicate rows | 6,232 | 6,032 | 200 |  |
| Drop duplicate order_id rows (keep first) | 6,032 | 5,982 | 50 |  |
| Drop missing/non-positive quantity | 5,982 | 5,937 | 45 | Returns use order_status, so negative quantity = data error. |
| Drop missing/non-positive unit_price | 5,937 | 5,907 | 30 |  |
| Drop discount_pct outside 0-70% | 5,907 | 5,881 | 26 | 182 missing discounts treated as 0% before this check. |
| Drop rows with unrecognised order_status | 5,881 | 5,881 | 0 |  |
| Remove extreme unit-price outliers (per-product Q3 + 3*IQR) | 5,881 | 5,849 | 32 | Grouped by product so high-ticket items are not penalised for costing more than other categories. |

## Unknown values kept (not dropped)

- `city` = Unknown: 148 rows
- `payment_method` = Unknown: 113 rows
- `customer_segment` = Unknown: 89 rows
- `sales_channel` = Unknown: 60 rows
- `gender` = Unknown: 89 rows

Missing city/payment/segment/channel/gender values are kept as `Unknown` instead of dropping otherwise-valid orders; they are excluded from rankings of that dimension. Missing discounts are treated as 0%. Revenue is always recomputed from quantity, unit price and discount, and only completed orders recognise revenue.
