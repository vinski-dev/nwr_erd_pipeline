-- Streamlined Transformed Data Profiler (Complementing dbt tests)
-- Focuses purely on core Silver and Gold table volumes and population status.

WITH model_volumes AS (

    -- 1. dim_players Volume & Population
    SELECT
        'dim_players' AS table_name,
        'table_row_count' AS checked_column,
        'Volume Check' AS anomaly_type,
        CAST(COUNT(*) AS STRING) AS anomaly_metric,
        CASE WHEN COUNT(*) > 0 THEN '✅ Populated' ELSE '⚠️ Empty Table' END AS status
    FROM `nwr-data-platform.dbt_erd_nwr_silver.dim_players`

    UNION ALL

    -- 2. fct_campaign_redemption Volume & Population
    SELECT
        'fct_campaign_redemption' AS table_name,
        'table_row_count' AS checked_column,
        'Volume Check' AS anomaly_type,
        CAST(COUNT(*) AS STRING) AS anomaly_metric,
        CASE WHEN COUNT(*) > 0 THEN '✅ Populated' ELSE '⚠️ Empty Table' END AS status
    FROM `nwr-data-platform.dbt_erd_nwr_silver.fct_campaign_redemption`

    UNION ALL

    -- 3. fct_ratings Volume & Population
    SELECT
        'fct_ratings' AS table_name,
        'table_row_count' AS checked_column,
        'Volume Check' AS anomaly_type,
        CAST(COUNT(*) AS STRING) AS anomaly_metric,
        CASE WHEN COUNT(*) > 0 THEN '✅ Populated' ELSE '⚠️ Empty Table' END AS status
    FROM `nwr-data-platform.dbt_erd_nwr_silver.fct_ratings`

    UNION ALL

    -- 4. mart_player_daily_summary Volume & Population
    SELECT
        'mart_player_daily_summary' AS table_name,
        'table_row_count' AS checked_column,
        'Volume Check' AS anomaly_type,
        CAST(COUNT(*) AS STRING) AS anomaly_metric,
        CASE WHEN COUNT(*) > 0 THEN '✅ Populated' ELSE '⚠️ Empty Table' END AS status
    FROM `nwr-data-platform.dbt_erd_nwr_gold.mart_player_daily_summary`

    UNION ALL

    -- 5. mart_campaign_performance Volume & Population
    SELECT
        'mart_campaign_performance' AS table_name,
        'table_row_count' AS checked_column,
        'Volume Check' AS anomaly_type,
        CAST(COUNT(*) AS STRING) AS anomaly_metric,
        CASE WHEN COUNT(*) > 0 THEN '✅ Populated' ELSE '⚠️ Empty Table' END AS status
    FROM `nwr-data-platform.dbt_erd_nwr_gold.mart_campaign_performance`
)

SELECT
    table_name,
    checked_column,
    anomaly_type,
    anomaly_metric,
    status
FROM model_volumes
ORDER BY table_name;
