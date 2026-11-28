-- 1. Define dataset and specific list of tables to profile (DML-free for BigQuery Sandbox compatibility)
DECLARE project_dataset STRING DEFAULT 'nwr-data-platform.bronze';
DECLARE target_tables ARRAY<STRING> DEFAULT ['cms_players', 'cms_ratings', 'loyalty_members', 'promo_redemptions'];
DECLARE dynamic_sql STRING;

-- 2. Generate a single CTE-wrapped SELECT statement from INFORMATION_SCHEMA.COLUMNS (no TEMP TABLE / INSERT DML)
SET dynamic_sql = (
    SELECT
        'WITH ProfilingResults AS (' ||
        STRING_AGG(
            FORMAT("""
                SELECT
                    '%s' AS table_name,
                    '%s' AS column_name,
                    '%s' AS data_type,
                    COUNT(*) AS total_rows,
                    COUNT(%s) AS non_null_count,
                    COUNTIF(%s IS NULL) AS null_count,
                    ROUND(SAFE_DIVIDE(COUNTIF(%s IS NULL), COUNT(*)) * 100, 2) AS null_percentage,
                    APPROX_COUNT_DISTINCT(%s) AS distinct_values
                FROM `%s.%s`
            """,
            table_name, column_name, data_type, column_name, column_name, column_name, column_name, project_dataset, table_name),
            " UNION ALL "
        ) ||
        """)
        SELECT
            table_name,
            column_name,
            data_type,
            total_rows,
            distinct_values,
            null_percentage,

            -- 1. The Primary Key Test
            CASE
                WHEN total_rows = 0 THEN 'Empty Table'
                WHEN distinct_values = total_rows THEN '✅ Possible PK (100% Unique)'
                ELSE 'Contains Duplicates'
            END AS uniqueness_status,

            -- 2. The Categorical Test
            CASE
                WHEN distinct_values <= 50 AND total_rows > 50 THEN '📊 Categorical (Dashboard Filter)'
                WHEN data_type IN ('INT64', 'FLOAT64', 'NUMERIC') AND distinct_values > 50 THEN '📈 Continuous Metric'
                ELSE 'High Cardinality / Text'
            END AS column_grain,

            -- 3. The Null Check
            CASE
                WHEN null_percentage > 0 THEN CONCAT('⚠️ ', CAST(null_percentage AS STRING), '% Null')
                ELSE '✅ 100% Complete'
            END AS completeness_status

        FROM ProfilingResults
        ORDER BY table_name, column_name
        """
    FROM `nwr-data-platform.bronze.INFORMATION_SCHEMA.COLUMNS`
    WHERE table_name IN UNNEST(target_tables)
);

-- 3. Execute the single read-only profiling query
EXECUTE IMMEDIATE dynamic_sql;
