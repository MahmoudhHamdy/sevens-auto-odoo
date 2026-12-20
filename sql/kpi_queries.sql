-- ============================================================================
-- Sevens Automotive Trading - analytical layer
-- Runs directly against the Odoo PostgreSQL database.
--   docker exec -it odoo-db psql -U odoo -d <database> -f kpi_queries.sql
-- Every query below backs one finding in the case study.
-- ============================================================================


-- ---------------------------------------------------------------------------
-- 1. Headline KPIs for the trading period
-- ---------------------------------------------------------------------------
SELECT
    COUNT(*)                                            AS units_sold,
    ROUND(SUM(v.sale_price))                            AS revenue_sar,
    ROUND(SUM(v.sale_price - v.total_cost))             AS gross_margin_sar,
    ROUND(AVG(v.margin_pct)::numeric, 2)                AS avg_margin_pct,
    ROUND(AVG(v.sale_date - v.purchase_date)::numeric, 1) AS avg_days_to_sell,
    ROUND(AVG(v.sale_price))                            AS avg_selling_price
FROM sevens_vehicle v
WHERE v.state = 'sold';


-- ---------------------------------------------------------------------------
-- 2. The ageing penalty: what every extra month on the lot costs
--    Finding: margin erodes monotonically with time on lot.
-- ---------------------------------------------------------------------------
-- days_to_sell is already a stored computed column on sevens_vehicle,
-- so the bucket is derived from it rather than recomputed here.
SELECT
    CASE
        WHEN v.days_to_sell <= 30 THEN '1. 0-30 days'
        WHEN v.days_to_sell <= 60 THEN '2. 31-60 days'
        WHEN v.days_to_sell <= 90 THEN '3. 61-90 days'
        ELSE                           '4. 90+ days'
    END                                               AS ageing_bucket,
    COUNT(*)                                          AS units,
    ROUND(AVG(v.margin_pct)::numeric, 2)              AS avg_margin_pct,
    ROUND(AVG(v.sale_price - v.total_cost))           AS avg_margin_sar,
    ROUND(SUM(v.sale_price - v.total_cost))           AS total_margin_sar
FROM sevens_vehicle v
WHERE v.state = 'sold'
GROUP BY 1
ORDER BY 1;


-- ---------------------------------------------------------------------------
-- 3. Where the cheap metal comes from: margin by acquisition channel
--    Finding: auction-sourced units carry the widest margin.
-- ---------------------------------------------------------------------------
SELECT
    v.acquisition_channel,
    COUNT(*)                                          AS units_sold,
    ROUND(AVG(v.purchase_cost))                       AS avg_buy_cost,
    ROUND(AVG(v.total_cost - v.purchase_cost))        AS avg_recon_cost,
    ROUND(AVG(v.margin_pct)::numeric, 2)              AS avg_margin_pct,
    ROUND(AVG(v.sale_date - v.purchase_date)::numeric, 1) AS avg_days_to_sell
FROM sevens_vehicle v
WHERE v.state = 'sold'
GROUP BY v.acquisition_channel
ORDER BY avg_margin_pct DESC;


-- ---------------------------------------------------------------------------
-- 4. Model-level contribution: volume vs. margin vs. capital turn
--    Finding: a model is only attractive when margin AND turn are acceptable.
-- ---------------------------------------------------------------------------
SELECT
    mk.name                                           AS make,
    md.name                                           AS model,
    md.segment,
    COUNT(*)                                          AS units_sold,
    ROUND(AVG(v.sale_price))                          AS avg_price,
    ROUND(AVG(v.margin_pct)::numeric, 2)              AS avg_margin_pct,
    ROUND(SUM(v.sale_price - v.total_cost))           AS total_margin_sar,
    ROUND(AVG(v.sale_date - v.purchase_date)::numeric, 1) AS avg_days_to_sell,
    -- annualised return on the capital each unit ties up
    ROUND((AVG(v.margin_pct) * 365.0 /
           NULLIF(AVG(v.sale_date - v.purchase_date), 0))::numeric, 1) AS annualised_margin_pct
FROM sevens_vehicle v
JOIN sevens_vehicle_model md ON md.id = v.model_id
JOIN sevens_vehicle_make  mk ON mk.id = v.make_id
WHERE v.state = 'sold'
GROUP BY mk.name, md.name, md.segment
HAVING COUNT(*) >= 5
ORDER BY annualised_margin_pct DESC;


-- ---------------------------------------------------------------------------
-- 5. Conversion rate and discount discipline by salesperson
-- ---------------------------------------------------------------------------
SELECT
    u.id                                              AS user_id,
    p.name                                            AS salesperson,
    b.name                                            AS showroom,
    COUNT(*)                                          AS deals,
    SUM(CASE WHEN d.state = 'delivered' THEN 1 ELSE 0 END) AS won,
    ROUND(100.0 * SUM(CASE WHEN d.state = 'delivered' THEN 1 ELSE 0 END)
          / NULLIF(COUNT(*) FILTER (WHERE d.state IN ('delivered', 'cancelled')), 0), 1)
                                                      AS win_rate_pct,
    ROUND(AVG(CASE WHEN d.state = 'delivered'
              THEN 100.0 * d.discount_amount / NULLIF(d.sale_price + d.discount_amount, 0) END)::numeric, 2)
                                                      AS avg_discount_pct,
    ROUND(SUM(CASE WHEN d.state = 'delivered' THEN d.gross_margin ELSE 0 END))
                                                      AS margin_delivered_sar
FROM sevens_deal d
JOIN res_users   u ON u.id = d.salesperson_id
JOIN res_partner p ON p.id = u.partner_id
JOIN sevens_vehicle v ON v.id = d.vehicle_id
JOIN sevens_branch  b ON b.id = v.branch_id
GROUP BY u.id, p.name, b.name
ORDER BY win_rate_pct DESC NULLS LAST;


-- ---------------------------------------------------------------------------
-- 6. Why deals are lost, split by payment method
--    Finding: rejected finance dominates the loss pool.
-- ---------------------------------------------------------------------------
SELECT
    d.payment_method,
    COUNT(*) FILTER (WHERE d.state IN ('delivered', 'cancelled'))      AS closed_deals,
    ROUND(100.0 * COUNT(*) FILTER (WHERE d.state = 'delivered')
          / NULLIF(COUNT(*) FILTER (WHERE d.state IN ('delivered', 'cancelled')), 0), 1)
                                                                       AS win_rate_pct,
    COUNT(*) FILTER (WHERE d.lost_reason = 'financing')                AS lost_financing,
    COUNT(*) FILTER (WHERE d.lost_reason = 'price')                    AS lost_price,
    COUNT(*) FILTER (WHERE d.lost_reason = 'competitor')               AS lost_competitor
FROM sevens_deal d
GROUP BY d.payment_method
ORDER BY win_rate_pct DESC;


-- ---------------------------------------------------------------------------
-- 7. Capital tied up in standing stock, by ageing bucket
--    Finding: the cash locked in 90+ day units is the single biggest lever.
-- ---------------------------------------------------------------------------
SELECT
    CASE
        WHEN CURRENT_DATE - v.purchase_date <= 30 THEN '1. 0-30 days'
        WHEN CURRENT_DATE - v.purchase_date <= 60 THEN '2. 31-60 days'
        WHEN CURRENT_DATE - v.purchase_date <= 90 THEN '3. 61-90 days'
        ELSE                                            '4. 90+ days'
    END                                               AS ageing_bucket,
    COUNT(*)                                          AS units,
    ROUND(SUM(v.total_cost))                          AS capital_tied_sar,
    ROUND(AVG(CURRENT_DATE - v.purchase_date)::numeric, 1) AS avg_days_held
FROM sevens_vehicle v
WHERE v.state IN ('in_stock', 'reserved')
GROUP BY 1
ORDER BY 1;


-- ---------------------------------------------------------------------------
-- 8. Monthly trend: revenue, margin and inventory turn
-- ---------------------------------------------------------------------------
SELECT
    DATE_TRUNC('month', v.sale_date)::date            AS month,
    COUNT(*)                                          AS units_sold,
    ROUND(SUM(v.sale_price))                          AS revenue_sar,
    ROUND(SUM(v.sale_price - v.total_cost))           AS margin_sar,
    ROUND(AVG(v.margin_pct)::numeric, 2)              AS avg_margin_pct,
    ROUND(AVG(v.sale_date - v.purchase_date)::numeric, 1) AS avg_days_to_sell
FROM sevens_vehicle v
WHERE v.state = 'sold'
GROUP BY 1
ORDER BY 1;


-- ---------------------------------------------------------------------------
-- 9. Showroom scorecard
-- ---------------------------------------------------------------------------
SELECT
    b.name                                            AS showroom,
    COUNT(DISTINCT v.id) FILTER (WHERE v.state = 'sold')          AS units_sold,
    COUNT(DISTINCT v.id) FILTER (WHERE v.state IN ('in_stock', 'reserved')) AS units_in_stock,
    ROUND(SUM(CASE WHEN v.state = 'sold' THEN v.sale_price - v.total_cost ELSE 0 END))
                                                      AS margin_sar,
    ROUND(100.0 * COUNT(d.id) FILTER (WHERE d.state = 'delivered')
          / NULLIF(COUNT(d.id) FILTER (WHERE d.state IN ('delivered', 'cancelled')), 0), 1)
                                                      AS win_rate_pct
FROM sevens_branch b
LEFT JOIN sevens_vehicle v ON v.branch_id = b.id
LEFT JOIN sevens_deal    d ON d.vehicle_id = v.id
GROUP BY b.name
ORDER BY margin_sar DESC;


-- ---------------------------------------------------------------------------
-- 10. Reconditioning spend: is the repair bill buying margin back?
-- ---------------------------------------------------------------------------
SELECT
    c.cost_type,
    COUNT(DISTINCT c.vehicle_id)                      AS units_touched,
    ROUND(SUM(c.amount))                              AS total_spend_sar,
    ROUND(AVG(c.amount))                              AS avg_per_unit,
    ROUND(AVG(v.margin_pct)::numeric, 2)              AS avg_margin_pct_of_those_units
FROM sevens_vehicle_cost c
JOIN sevens_vehicle v ON v.id = c.vehicle_id
WHERE v.state = 'sold'
GROUP BY c.cost_type
ORDER BY total_spend_sar DESC;
