"""Simulated multi-source data generation for high-value retail store analytics."""

from datetime import datetime  # noqa: F401  (kept for reference of "today" semantics)

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Atelier",
    "Maison Aurora",
    "Velvet Lane",
    "Crown & Co",
    "Noble Thread",
]

DOMAIN_TYPES = [
    "Member Community",
    "Mini Program",
    "Official Account",
    "Offline Only",
]

REGIONS = {
    "East China": ["Shanghai", "Hangzhou"],
    "South China": ["Shenzhen", "Guangzhou"],
    "North China": ["Beijing", "Tianjin"],
}

VALUE_TYPE_HIGH = "High Value"
VALUE_TYPE_MASS = "Mass Market"

BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
WAREHOUSE_REPOS = ["wh-east-01", "wh-south-01", "wh-north-01", "wh-east-02", "wh-south-02"]

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["store_key", "trans_date", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed: int = 42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_store_table(num_stores)
        warehouse_df = self._generate_warehouse_table()
        sales_df = self._generate_sales_table(num_sales, store_df)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Table builders
    # ------------------------------------------------------------------
    def _generate_store_table(self, num_stores: int) -> pd.DataFrame:
        today = pd.Timestamp.now().normalize()
        region_names = list(REGIONS.keys())
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            store_id = f"S{store_key:04d}"
            region = region_names[i % len(region_names)]
            city = REGIONS[region][(i // len(region_names)) % 2]
            # Some brand names are intentionally empty to exercise cleansing.
            brand = None if i % 7 == 6 else BRANDS[i % len(BRANDS)]
            domain = DOMAIN_TYPES[i % len(DOMAIN_TYPES)]
            value_type = VALUE_TYPE_HIGH if i % 2 == 0 else VALUE_TYPE_MASS
            # Opening dates are 600-900 days ago so that simulated sales
            # (generated within the last 540 days) never precede the opening.
            opening_offset = int(self._rng.integers(600, 900))
            opening_date = today - pd.Timedelta(days=opening_offset)
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": f"{region}/{city}/{store_id}",
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening_date,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_warehouse_table(self) -> pd.DataFrame:
        return pd.DataFrame(
            {"biz_id": BIZ_IDS, "git_repo": WAREHOUSE_REPOS},
            columns=WAREHOUSE_COLUMNS,
        )

    def _generate_sales_table(self, num_sales: int, store_df: pd.DataFrame) -> pd.DataFrame:
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        today = pd.Timestamp.now().normalize()
        store_keys = store_df["store_key"].to_numpy()

        chosen_keys = self._rng.choice(store_keys, size=num_sales)
        days_ago = self._rng.integers(0, 540, size=num_sales)
        trans_dates = pd.DatetimeIndex(
            [today - pd.Timedelta(days=int(d)) for d in days_ago]
        )
        amounts = np.round(self._rng.uniform(100.0, 3000.0, size=num_sales), 2)
        biz_ids = self._rng.choice(BIZ_IDS, size=num_sales)

        # Inject anomalies so that the cleansing stage has work to do:
        # NULL amounts and non-positive amounts.
        if num_sales >= 5:
            perm = self._rng.permutation(num_sales)
            n_bad = max(1, int(0.03 * num_sales))
            null_idx = perm[:n_bad]
            neg_idx = perm[n_bad:2 * n_bad]
            amounts[null_idx] = np.nan
            amounts[neg_idx] = -np.abs(amounts[neg_idx])

        return pd.DataFrame(
            {
                "store_key": chosen_keys,
                "trans_date": trans_dates,
                "amount": amounts,
                "biz_id": biz_ids,
            },
            columns=SALES_COLUMNS,
        )
