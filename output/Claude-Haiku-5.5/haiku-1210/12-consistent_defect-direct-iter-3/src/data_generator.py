"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store_df     - store dimension table
  * sales_df     - sales detail table
  * warehouse_df - warehouse information table
"""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Maison Verde",
    "Noble Timepiece",
    "Crest Boutique",
    "Velvet Lane",
]

ORG_PATHS = [
    "Group/East/Shanghai",
    "Group/North/Beijing",
    "Group/South/Shenzhen",
    "Group/West/Chengdu",
]

PRIVATE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise Partner",
]

A_VALUE_TYPES = ["High", "Low"]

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

NUM_BUSINESS_GROUPS = 5


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Store dimension table
    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores):
        now = pd.Timestamp(datetime.now()).normalize()
        rows = []
        for i in range(num_stores):
            if i == 0:
                a_type, domain = "High", "Headquarters Direct"
            elif i == 1:
                a_type, domain = "High", "Regional Focus"
            else:
                a_type = A_VALUE_TYPES[0] if self.rng.random() < 0.5 else A_VALUE_TYPES[1]
                domain = PRIVATE_DOMAIN_TYPES[self.rng.integers(len(PRIVATE_DOMAIN_TYPES))]

            # Some brand names are intentionally missing to exercise cleansing.
            if self.rng.random() < 0.08:
                brand = None
            else:
                brand = BRANDS[self.rng.integers(len(BRANDS))]

            org_path = ORG_PATHS[self.rng.integers(len(ORG_PATHS))]
            opening_offset = int(self.rng.integers(400, 1500))
            opening_date = now - pd.Timedelta(days=opening_offset)

            rows.append(
                {
                    "store_key": i + 1,
                    "store_id": f"ST{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain,
                    "a_value_type": a_type,
                    "opening_date": opening_date,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    # ------------------------------------------------------------------ #
    # Warehouse information table
    # ------------------------------------------------------------------ #
    def _generate_warehouses(self):
        rows = []
        for k in range(1, NUM_BUSINESS_GROUPS + 1):
            rows.append({"biz_id": f"BIZ{k:03d}", "git_repo": f"git-repo-{k:02d}"})
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    # ------------------------------------------------------------------ #
    # Sales detail table
    # ------------------------------------------------------------------ #
    def _generate_sales(self, store_df, warehouse_df, num_sales):
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        now = pd.Timestamp(datetime.now()).normalize()
        n_stores = len(store_df)

        # Guarantee every store has at least one transaction when possible.
        store_idx = np.array(
            [
                j % n_stores if j < n_stores else int(self.rng.integers(n_stores))
                for j in range(num_sales)
            ],
            dtype=int,
        )

        openings = pd.to_datetime(store_df["opening_date"]).reset_index(drop=True)
        opening_values = pd.DatetimeIndex(openings.iloc[store_idx].to_numpy())
        spans = np.maximum((now - pd.DatetimeIndex(opening_values)).days.to_numpy(), 1)

        # Offsets below zero create transactions earlier than opening date (outliers).
        offsets = self.rng.integers(-60, spans)
        trans_dates = opening_values + pd.to_timedelta(offsets, unit="D")

        amounts = self.rng.uniform(50.0, 3000.0, num_sales).round(2)
        r = self.rng.random(num_sales)
        amounts = np.where(r < 0.03, -amounts, amounts)           # non-positive amounts
        r2 = self.rng.random(num_sales)
        amounts = np.where(r2 < 0.03, np.nan, amounts)            # NULL amounts

        biz_ids = self.rng.choice(warehouse_df["biz_id"].to_numpy(), num_sales)
        store_keys = store_df["store_key"].to_numpy()[store_idx]

        sales_df = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(np.asarray(trans_dates)),
                "store_key": store_keys,
                "amount": amounts.astype(float),
                "biz_id": biz_ids,
            },
            columns=SALES_COLUMNS,
        )

        # Inject duplicate records to exercise deduplication.
        dup_count = max(1, int(num_sales * 0.05))
        dup_idx = self.rng.integers(0, num_sales, size=dup_count)
        sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx]], ignore_index=True)
        sales_df = sales_df.sample(frac=1.0, random_state=self.seed).reset_index(drop=True)
        return sales_df
