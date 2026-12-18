"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Maison Verde",
    "Noble Timepiece",
    "Velvet Crest",
    "",
    None,
]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
NON_HIGH_VALUE_TYPES = ["Standard", "Mass Market"]
REGIONS = ["North China", "South China", "East China", "West China"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)
        self.warehouse_count = 5

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df)
        return store_df, sales_df, warehouse_df

    def _pick(self, options):
        return options[int(self.rng.integers(len(options)))]

    def _generate_stores(self, num_stores):
        now = pd.Timestamp(datetime.now().date())
        rows = []
        for i in range(num_stores):
            is_high_value = i == 0 or self.rng.random() < 0.7
            if i == 0:
                private_domain = "Headquarters Direct"
            else:
                private_domain = self._pick(PRIVATE_DOMAIN_TYPES)
            region = self._pick(REGIONS)
            city_no = int(self.rng.integers(1, 6))
            opening = now - pd.Timedelta(days=int(self.rng.integers(400, 1500)))
            rows.append(
                {
                    "store_key": i + 1,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": self._pick(BRAND_NAMES),
                    "org_path": f"{region}/City-{city_no}/Store-{i + 1:04d}",
                    "private_domain_type": private_domain,
                    "a_value_type": "High Value"
                    if is_high_value
                    else self._pick(NON_HIGH_VALUE_TYPES),
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_warehouses(self):
        rows = [
            {"biz_id": f"BIZ{idx:03d}", "git_repo": f"WH-{idx:03d}"}
            for idx in range(1, self.warehouse_count + 1)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, num_sales, store_df, warehouse_df):
        now = pd.Timestamp(datetime.now().date())
        store_keys = store_df["store_key"].to_numpy()
        biz_ids = warehouse_df["biz_id"].to_numpy()
        rows = []
        for j in range(num_sales):
            if j < 3:
                # Guarantee a few clean transactions for the first high-value store.
                key = int(store_keys[0])
                amount = round(float(self.rng.uniform(50, 2000)), 2)
            else:
                key = int(store_keys[int(self.rng.integers(len(store_keys)))])
                r = self.rng.random()
                if r < 0.03:
                    amount = np.nan  # missing amount
                elif r < 0.05:
                    amount = -round(float(self.rng.uniform(10, 500)), 2)  # outlier
                else:
                    amount = round(float(self.rng.uniform(10, 5000)), 2)
            days_ago = int(self.rng.integers(0, 365))
            rows.append(
                {
                    "trans_date": now - pd.Timedelta(days=days_ago),
                    "store_key": key,
                    "amount": amount,
                    "biz_id": str(biz_ids[int(self.rng.integers(len(biz_ids)))]),
                }
            )
        # Inject a few duplicated transactions so deduplication has work to do.
        if rows:
            for _ in range(min(3, len(rows))):
                rows.append(dict(rows[int(self.rng.integers(len(rows)))]))
        return pd.DataFrame(rows, columns=SALES_COLUMNS)
