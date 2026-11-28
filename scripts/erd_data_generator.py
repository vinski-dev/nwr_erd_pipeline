import datetime
import sys
import numpy as np
import pandas as pd
from faker import Faker
from google.api_core.exceptions import NotFound
from google.cloud import bigquery

# Initialize Faker and seeds for reproducibility
fake = Faker()
Faker.seed(42)
np.random.seed(42)

SANDBOX_EXPIRATION_MS = 50 * 24 * 60 * 60 * 1000  # 50 days (< 60-day BigQuery Sandbox limit)


def ensure_dataset_expiration(client: bigquery.Client, dataset_name: str, location: str = "US"):
    """Ensure dataset exists and has both default_table_expiration_ms and default_partition_expiration_ms < 60 days for BigQuery Sandbox compatibility."""
    dataset_ref = f"{client.project}.{dataset_name}"
    try:
        dataset = client.get_dataset(dataset_ref)
    except NotFound:
        dataset = bigquery.Dataset(dataset_ref)
        dataset.location = location
        dataset.default_table_expiration_ms = SANDBOX_EXPIRATION_MS
        dataset.default_partition_expiration_ms = SANDBOX_EXPIRATION_MS
        client.create_dataset(dataset, exists_ok=True)
        print(f"Created dataset {dataset_ref} with 50-day default table and partition expiration.")
        return

    needs_update = (
        not dataset.default_table_expiration_ms
        or dataset.default_table_expiration_ms > SANDBOX_EXPIRATION_MS
        or not dataset.default_partition_expiration_ms
        or dataset.default_partition_expiration_ms > SANDBOX_EXPIRATION_MS
    )
    if needs_update:
        dataset.default_table_expiration_ms = SANDBOX_EXPIRATION_MS
        dataset.default_partition_expiration_ms = SANDBOX_EXPIRATION_MS
        client.update_dataset(dataset, ["default_table_expiration_ms", "default_partition_expiration_ms"])
        print(f"Updated dataset {dataset_ref} default table & partition expiration to 50 days.")

    # Remove any legacy pre-Sandbox tables/views lacking expiration (< 60 days) so dbt build --full-refresh recreates them cleanly
    exp_limit = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=59)
    for item in client.list_tables(dataset_ref):
        tbl_ref = f"{dataset_ref}.{item.table_id}"
        tbl = client.get_table(tbl_ref)
        if tbl.expires is None or tbl.expires > exp_limit:
            client.delete_table(tbl_ref, not_found_ok=True)
            print(f"Dropped legacy non-expiring relation {tbl_ref} for Sandbox compatibility.")


def generate_and_load_bronze_data(dataset_id="bronze", num_profiles=1000, num_ratings=5000, num_redemptions=1500):
    load_timestamp = pd.Timestamp.now()

    print("Generating synthetic data...")

    # 1. Generate Base PII Profiles
    base_profiles = pd.DataFrame(
        [
            {
                "first_name": fake.first_name(),
                "last_name": fake.last_name(),
                "email": f"usr_{i}_{fake.email()}",
                "dob": fake.date_of_birth(minimum_age=21, maximum_age=80),
            }
            for i in range(num_profiles)
        ]
    )

    # 2. Build bronze.cms_players (80% of base profiles)
    cms_players = base_profiles.sample(frac=0.8, random_state=1).assign(
        cms_player_id=lambda x: ["CMS" + str(i).zfill(5) for i in range(len(x))],
        _loaded_at=load_timestamp,
    )[["cms_player_id", "first_name", "last_name", "email", "dob", "_loaded_at"]]

    # 3. Build bronze.loyalty_members (70% of base profiles - preserving email for intentional crossover overlap)
    loyalty_members = base_profiles.sample(frac=0.7, random_state=2).assign(
        member_no=lambda x: ["LOY" + str(i).zfill(5) for i in range(len(x))],
        tier=lambda x: np.random.choice(
            ["Classic", "Silver", "Gold", "Platinum"], size=len(x), p=[0.5, 0.3, 0.15, 0.05]
        ),
        enroll_date=lambda x: [fake.date_between(start_date="-5y", end_date="today") for _ in range(len(x))],
        _loaded_at=load_timestamp,
    )[
        [
            "member_no",
            "first_name",
            "last_name",
            "email",
            "dob",
            "tier",
            "enroll_date",
            "_loaded_at",
        ]
    ]

    # 4. Build bronze.cms_ratings (Strictly raw telemetry, no theo calculations)
    ratings = pd.DataFrame({"cms_player_id": np.random.choice(cms_players["cms_player_id"], size=num_ratings)}).assign(
        rating_ts=lambda x: [fake.date_time_between(start_date="-30d", end_date="now") for _ in range(len(x))],
        game_type=lambda x: np.random.choice(
            ["Slots", "Baccarat", "Blackjack", "Roulette"],
            size=len(x),
            p=[0.7, 0.1, 0.1, 0.1],
        ),
        coin_in=lambda x: np.round(np.random.uniform(50, 5000, len(x)), 2),
        house_edge=lambda x: np.where(x["game_type"] == "Slots", 0.08, 0.015),
        _loaded_at=load_timestamp,
    )[
        [
            "cms_player_id",
            "rating_ts",
            "game_type",
            "coin_in",
            "house_edge",
            "_loaded_at",
        ]
    ]

    # 5. Build bronze.promo_redemptions
    redemptions = pd.DataFrame(
        {"member_no": np.random.choice(loyalty_members["member_no"], size=num_redemptions)}
    ).assign(
        campaign_id=lambda x: np.random.choice(["CMP_001", "CMP_002", "CMP_003", "CMP_004"], size=len(x)),
        redemption_ts=lambda x: [fake.date_time_between(start_date="-30d", end_date="now") for _ in range(len(x))],
        offer_amount=lambda x: np.round(np.random.uniform(10, 250, len(x)), 2),
        _loaded_at=load_timestamp,
    )[
        ["campaign_id", "member_no", "redemption_ts", "offer_amount", "_loaded_at"]
    ]

    # Initialize BigQuery client
    client = bigquery.Client()

    # Configure Sandbox-compatible default table expiration (< 60 days) on bronze and downstream dbt datasets
    for ds in [dataset_id, "dbt_erd_nwr", "dbt_erd_nwr_silver", "dbt_erd_nwr_gold", "snapshots"]:
        ensure_dataset_expiration(client, ds)

    # Drop existing snapshot table before full-refresh dbt build so dbt snapshot uses CREATE TABLE (DDL) instead of MERGE (DML blocked in Sandbox)
    client.delete_table(f"{client.project}.snapshots.snp_players", not_found_ok=True)

    tables = {
        "cms_players": cms_players,
        "loyalty_members": loyalty_members,
        "cms_ratings": ratings,
        "promo_redemptions": redemptions,
    }

    print(f"Loading data directly into BigQuery dataset `{client.project}.{dataset_id}`...")

    errors = []
    for table_name, df in tables.items():
        table_id = f"{client.project}.{dataset_id}.{table_name}"
        job_config = bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE")
        try:
            # Remove pre-existing non-expiring table metadata if present so it inherits dataset expiration
            client.delete_table(table_id, not_found_ok=True)
            job = client.load_table_from_dataframe(df, table_id, job_config=job_config)
            job.result()
            print(f"Successfully loaded {len(df)} rows into {table_id}")
        except Exception as e:
            print(f"ERROR loading {table_id}: {e}", file=sys.stderr)
            errors.append((table_id, str(e)))

    if errors:
        raise RuntimeError(f"Failed to load {len(errors)} BigQuery table(s): {errors}")


if __name__ == "__main__":
    generate_and_load_bronze_data()
