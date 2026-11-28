from pathlib import Path
import pandas as pd
from google.cloud import bigquery

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent


def extract_campaign_data():
    print("Authenticating and fetching from BigQuery...")

    client = bigquery.Client(project="nwr-data-platform", location="US")

    # Query the gold mart table built by dbt_build_models
    query = """
        SELECT
            campaign_id,
            SUM(offer_amount) AS total_offer_amount,
            SUM(trip_coin_in) AS total_coin_in,
            SUM(trip_theoretical_win) AS total_theo_win,
            SUM(campaign_net_margin) AS total_net_margin
        FROM
            `nwr-data-platform.dbt_erd_nwr_gold.mart_campaign_performance`
        WHERE
            DATE(redemption_date) >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)
        GROUP BY
            campaign_id
    """

    print("Executing query...")
    df = client.query(query).to_dataframe()

    print("Processing metrics...")
    out_df = (
        df.assign(margin_roi=lambda x: (x["total_net_margin"] / x["total_offer_amount"]).round(2))
        .sort_values(by="margin_roi", ascending=False)
    )

    data_dir = PROJECT_ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    output_path = data_dir / "campaign_summary_failsafe.csv"
    out_df.to_csv(output_path, index=False)

    print(f"Success! Live data secured locally in {output_path}")


if __name__ == "__main__":
    extract_campaign_data()
