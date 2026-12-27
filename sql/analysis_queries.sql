-- Retail Sales Data Cleaning & Analytics — SQL analysis queries
-- Engine: SQLite (built automatically from data/processed/retail_sales_cleaned.csv
-- by src/analysis.py; results are saved to reports/sql_results/).
-- Convention: revenue = net_amount for Completed orders only.
-- Returned/Cancelled orders never count as revenue.

-- Q1: Monthly revenue trend with orders, AOV and month-on-month growth
WITH monthly AS (
    SELECT
        year_month,
        COUNT(*)            AS orders,
        SUM(quantity)       AS units_sold,
        ROUND(SUM(net_amount), 2) AS revenue,
        ROUND(AVG(net_amount), 2) AS avg_order_value
    FROM retail_sales
    WHERE order_status = 'Completed'
    GROUP BY year_month
)
SELECT
    year_month,
    orders,
    units_sold,
    revenue,
    avg_order_value,
    ROUND(100.0 * (revenue - LAG(revenue) OVER (ORDER BY year_month))
          / LAG(revenue) OVER (ORDER BY year_month), 2) AS revenue_mom_pct
FROM monthly
ORDER BY year_month;

-- Q2: Revenue by category with share of total
SELECT
    category,
    COUNT(*) AS orders,
    SUM(quantity) AS units_sold,
    ROUND(SUM(net_amount), 2) AS revenue,
    ROUND(AVG(net_amount), 2) AS avg_order_value,
    ROUND(AVG(discount_pct), 2) AS avg_discount_pct,
    ROUND(100.0 * SUM(net_amount) / SUM(SUM(net_amount)) OVER (), 2)
        AS revenue_share_pct
FROM retail_sales
WHERE order_status = 'Completed'
GROUP BY category
ORDER BY revenue DESC;

-- Q3: Top 10 products by revenue
SELECT
    product_name,
    category,
    COUNT(*) AS orders,
    SUM(quantity) AS units_sold,
    ROUND(SUM(net_amount), 2) AS revenue,
    ROUND(AVG(net_amount), 2) AS avg_order_value
FROM retail_sales
WHERE order_status = 'Completed'
GROUP BY product_name, category
ORDER BY revenue DESC
LIMIT 10;

-- Q4: City performance (revenue, orders, AOV, share)
SELECT
    city,
    COUNT(*) AS orders,
    COUNT(DISTINCT CASE WHEN customer_id <> 'UNKNOWN'
                        THEN customer_id END) AS customers,
    ROUND(SUM(net_amount), 2) AS revenue,
    ROUND(AVG(net_amount), 2) AS avg_order_value,
    ROUND(100.0 * SUM(net_amount) / SUM(SUM(net_amount)) OVER (), 2)
        AS revenue_share_pct
FROM retail_sales
WHERE order_status = 'Completed' AND city <> 'Unknown'
GROUP BY city
ORDER BY revenue DESC;

-- Q5: Payment method mix
SELECT
    payment_method,
    COUNT(*) AS orders,
    ROUND(SUM(net_amount), 2) AS revenue,
    ROUND(AVG(net_amount), 2) AS avg_order_value,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS order_share_pct,
    ROUND(100.0 * SUM(net_amount) / SUM(SUM(net_amount)) OVER (), 2)
        AS revenue_share_pct
FROM retail_sales
WHERE order_status = 'Completed' AND payment_method <> 'Unknown'
GROUP BY payment_method
ORDER BY revenue DESC;

-- Q6: Returns analysis by category
SELECT
    category,
    COUNT(*) AS total_orders,
    SUM(is_returned) AS returned_orders,
    ROUND(100.0 * SUM(is_returned) / COUNT(*), 2) AS return_rate_pct,
    ROUND(SUM(CASE WHEN is_returned = 1 THEN net_amount ELSE 0 END), 2)
        AS returned_value
FROM retail_sales
GROUP BY category
ORDER BY return_rate_pct DESC;

-- Q7: Customer segment performance
SELECT
    customer_segment,
    COUNT(*) AS orders,
    COUNT(DISTINCT CASE WHEN customer_id <> 'UNKNOWN'
                        THEN customer_id END) AS customers,
    ROUND(SUM(net_amount), 2) AS revenue,
    ROUND(AVG(net_amount), 2) AS avg_order_value,
    ROUND(AVG(discount_pct), 2) AS avg_discount_pct
FROM retail_sales
WHERE order_status = 'Completed'
GROUP BY customer_segment
ORDER BY revenue DESC;

-- Q8: Top 10 customers by lifetime spend (repeat-buyer view)
SELECT
    customer_id,
    customer_segment,
    COUNT(*) AS orders,
    ROUND(SUM(net_amount), 2) AS lifetime_spend,
    ROUND(AVG(net_amount), 2) AS avg_order_value,
    MIN(order_date) AS first_order,
    MAX(order_date) AS last_order
FROM retail_sales
WHERE order_status = 'Completed' AND customer_id <> 'UNKNOWN'
GROUP BY customer_id, customer_segment
ORDER BY lifetime_spend DESC
LIMIT 10;

-- Q9: Discount band vs order value (does deeper discounting lift AOV?)
SELECT
    CASE
        WHEN discount_pct = 0 THEN '0%'
        WHEN discount_pct <= 10 THEN '1-10%'
        WHEN discount_pct <= 20 THEN '11-20%'
        WHEN discount_pct <= 30 THEN '21-30%'
        ELSE '31%+'
    END AS discount_band,
    COUNT(*) AS orders,
    ROUND(SUM(net_amount), 2) AS revenue,
    ROUND(AVG(net_amount), 2) AS avg_order_value,
    ROUND(AVG(quantity), 2) AS avg_units_per_order
FROM retail_sales
WHERE order_status = 'Completed'
GROUP BY discount_band
ORDER BY MIN(discount_pct);

-- Q10: Sales channel and weekday pattern
SELECT
    sales_channel,
    weekday,
    COUNT(*) AS orders,
    ROUND(SUM(net_amount), 2) AS revenue,
    ROUND(AVG(net_amount), 2) AS avg_order_value
FROM retail_sales
WHERE order_status = 'Completed'
GROUP BY sales_channel, weekday
ORDER BY sales_channel,
         CASE weekday
             WHEN 'Monday' THEN 1 WHEN 'Tuesday' THEN 2
             WHEN 'Wednesday' THEN 3 WHEN 'Thursday' THEN 4
             WHEN 'Friday' THEN 5 WHEN 'Saturday' THEN 6
             ELSE 7
         END;
