-- Cross-platform totals include only delivery metrics.
WITH rollup AS (
    SELECT week_start, 'platform' AS scope, platform, spend, impressions, clicks
    FROM campaign_day
    UNION ALL
    SELECT week_start, 'total', '', spend, impressions, clicks
    FROM campaign_day
)
SELECT week_start, scope, platform,
       SUM(spend) / 1000000.0 AS spend,
       SUM(impressions) AS impressions,
       SUM(clicks) AS clicks
FROM rollup
GROUP BY week_start, scope, platform
ORDER BY week_start DESC, scope DESC, platform;
