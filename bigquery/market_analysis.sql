-- Market analysis on real US listings. BigQuery Standard SQL.
-- Table: analyticswarhouse1.car_market.listings (from clean_listings.py)
-- Run one query at a time. Read-only, so it works in the free sandbox.
-- Prices are US asking prices in USD: use them for value-loss patterns,
-- not as Saudi market prices.

-- 1. Load check: compare with the totals clean_listings.py printed.
SELECT COUNT(*)                            AS listings,
       COUNTIF(catalog_model IS NOT NULL)  AS matched_to_catalogue,
       SUM(price_usd)                      AS sum_price_usd,
       MIN(posting_date)                   AS first_ad,
       MAX(posting_date)                   AS last_ad
FROM `analyticswarhouse1.car_market.listings`;

-- 2. Value by age: median asking price per model, as % of the 1-3 year price.
--    Compares cars of different ages today; it does not follow the same car.
WITH base AS (
  SELECT catalog_make, catalog_model, price_usd,
         CASE WHEN age_years BETWEEN 1 AND 3   THEN 'a'
              WHEN age_years BETWEEN 4 AND 6   THEN 'b'
              WHEN age_years BETWEEN 7 AND 10  THEN 'c'
              WHEN age_years BETWEEN 11 AND 15 THEN 'd' END AS band
  FROM `analyticswarhouse1.car_market.listings`
  WHERE catalog_model IS NOT NULL AND title_status = 'clean'
), med AS (
  SELECT catalog_make, catalog_model, band, COUNT(*) AS n,
         APPROX_QUANTILES(price_usd, 100)[OFFSET(50)] AS p50
  FROM base WHERE band IS NOT NULL
  GROUP BY catalog_make, catalog_model, band
  HAVING COUNT(*) >= 20
), wide AS (
  SELECT catalog_make, catalog_model, SUM(n) AS listings,
         MAX(IF(band = 'a', p50, NULL)) AS usd_1_3y,
         MAX(IF(band = 'b', p50, NULL)) AS usd_4_6y,
         MAX(IF(band = 'c', p50, NULL)) AS usd_7_10y,
         MAX(IF(band = 'd', p50, NULL)) AS usd_11_15y
  FROM med GROUP BY catalog_make, catalog_model
)
SELECT *,
       ROUND(100 * usd_4_6y   / usd_1_3y, 1) AS pct_kept_4_6y,
       ROUND(100 * usd_7_10y  / usd_1_3y, 1) AS pct_kept_7_10y,
       ROUND(100 * usd_11_15y / usd_1_3y, 1) AS pct_kept_11_15y
FROM wide WHERE usd_1_3y IS NOT NULL
ORDER BY pct_kept_7_10y DESC;

-- 3. Mileage effect: median price by mileage band for cars 4-6 years old.
SELECT CASE WHEN odometer_km <  50000 THEN '1. under 50k km'
            WHEN odometer_km < 100000 THEN '2. 50-100k km'
            WHEN odometer_km < 150000 THEN '3. 100-150k km'
            WHEN odometer_km < 200000 THEN '4. 150-200k km'
            ELSE '5. 200k+ km' END                    AS mileage_band,
       COUNT(*)                                       AS listings,
       APPROX_QUANTILES(price_usd, 100)[OFFSET(50)]   AS median_price_usd
FROM `analyticswarhouse1.car_market.listings`
WHERE age_years BETWEEN 4 AND 6 AND title_status = 'clean'
GROUP BY mileage_band
ORDER BY mileage_band;

-- 4. Title effect: how much less a rebuilt car is advertised for,
--    within the same model and year.
WITH by_title AS (
  SELECT catalog_make, catalog_model, model_year,
         COUNTIF(title_status = 'rebuilt') AS n_rebuilt,
         COUNTIF(title_status = 'clean')   AS n_clean,
         AVG(IF(title_status = 'rebuilt', price_usd, NULL)) AS avg_rebuilt,
         AVG(IF(title_status = 'clean',   price_usd, NULL)) AS avg_clean
  FROM `analyticswarhouse1.car_market.listings`
  WHERE catalog_model IS NOT NULL
  GROUP BY catalog_make, catalog_model, model_year
)
SELECT SUM(n_rebuilt) AS rebuilt_listings,
       ROUND(100 * (SUM(avg_rebuilt * n_rebuilt) / SUM(avg_clean * n_rebuilt) - 1), 1)
         AS rebuilt_price_gap_pct
FROM by_title
WHERE n_rebuilt >= 3 AND n_clean >= 10;
