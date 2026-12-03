-- Spend here is the spend on campaign-day rows in this attribution group.
WITH rollup AS (
    SELECT week_start, 'campaign' AS scope, platform, account_id, campaign_id,
           campaign_name, conversion_event, click_window_days, view_window_days,
           attribution_model, conversion_date_basis, spend, conversions, conversion_value
    FROM campaign_day
    UNION ALL
    SELECT week_start, 'platform', platform, '', '', '',
           conversion_event, click_window_days, view_window_days, attribution_model,
           conversion_date_basis, spend, conversions, conversion_value
    FROM campaign_day
)
SELECT week_start, scope, platform, account_id, campaign_id,
       -- A rename must not split an ID. For detail rows the loader supplies the latest name.
       MAX(campaign_name) AS campaign_name,
       conversion_event, click_window_days, view_window_days,
       attribution_model, conversion_date_basis,
       SUM(spend) / 1000000.0 AS spend,
       SUM(conversions) / 1000000.0 AS conversions,
       CASE WHEN COUNT(conversion_value) = COUNT(*)
            THEN SUM(conversion_value) / 1000000.0 END AS conversion_value,
       1.0 * SUM(spend) / NULLIF(SUM(conversions), 0) AS cpa,
       CASE WHEN COUNT(conversion_value) = COUNT(*)
            THEN 1.0 * SUM(conversion_value) / NULLIF(SUM(spend), 0) END AS roas
FROM rollup
GROUP BY week_start, scope, platform, account_id, campaign_id,
         conversion_event, click_window_days, view_window_days,
         attribution_model, conversion_date_basis
ORDER BY week_start DESC, scope DESC, platform, account_id, campaign_id,
         conversion_event, click_window_days, view_window_days,
         attribution_model, conversion_date_basis;
