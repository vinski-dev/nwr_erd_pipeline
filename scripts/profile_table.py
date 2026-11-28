import os
import sys
from pathlib import Path
import pandas as pd
from google.cloud import bigquery

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent

RAW_SQL_PATH = PROJECT_ROOT / "sql" / "bq_data_profiler_01.sql"
TRANSFORMED_SQL_PATH = PROJECT_ROOT / "sql" / "bq_data_profiler_transformed.sql"


def configure_pandas_display():
    """Ensure pandas doesn't truncate our new health check columns."""
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 1000)
    pd.set_option("display.max_colwidth", None)
    pd.set_option("display.colheader_justify", "left")


def run_data_profiler(sql_file_path: str) -> pd.DataFrame:
    print(f"Executing profiling script: {sql_file_path}...\n")

    client = bigquery.Client()

    if not os.path.exists(sql_file_path):
        raise FileNotFoundError(f"Could not find {sql_file_path}")

    with open(sql_file_path, "r", encoding="utf-8") as file:
        profiling_script = file.read()

    parent_job = client.query(profiling_script)
    parent_job.result()  # Wait for completion

    # 1. Direct SELECT queries return their rows on parent_job directly
    try:
        df = parent_job.to_dataframe()
        if not df.empty:
            return df
    except Exception:
        pass

    # 2. Multi-statement scripts (DECLARE / EXECUTE IMMEDIATE) populate a child job
    for child_job in client.list_jobs(parent_job=parent_job):
        if child_job.destination:
            try:
                df = child_job.to_dataframe()
                if not df.empty:
                    return df
            except Exception:
                continue

    return pd.DataFrame()


if __name__ == "__main__":
    configure_pandas_display()

    stage_arg = sys.argv[1].strip().lower() if len(sys.argv) > 1 else "raw"
    if stage_arg in ("transformed", "silver", "gold"):
        sql_path = str(TRANSFORMED_SQL_PATH)
    elif stage_arg == "raw":
        sql_path = str(RAW_SQL_PATH)
    else:
        sql_path = stage_arg

    results_df = run_data_profiler(sql_path)

    if not results_df.empty:
        print("=== 🚀 Automated Data Quality Report ===")
        print(results_df.to_markdown(index=False))
    else:
        print("ERROR: No results returned. Check the SQL script execution.", file=sys.stderr)
        sys.exit(1)
