"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


BRANDS = [
    "Luxe Atelier",
    "Aurora Jewelry",
    "Velvet Timepiece",
    "Noble Leather",
    "Crystal Cosmetics",
    "Maison Silk",
]

ORG_PATHS = [
    "East China/Shanghai/Flagship Mall",
    "East China/Hangzhou/Downtown",
    "North China/Beijing/Central Plaza",
    "South China/Shenzhen/Harbor City",
    "West China/Chengdu/Riverside Center",
]

PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat", "App", "Website"]
RELEVANT_PRIVATE_DOMAIN_TYPES = PRIVATE_DOMAIN_TYPES[:3]

WAREHOUSE_COUNT = 5

SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)
        self.py_rng = random.Random(seed)
        self.now = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))

        warehouse_df = self._generate_warehouses()
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Table generators
    # ------------------------------------------------------------------
    def _generate_warehouses(self):
        rows = []
        for i in range(WAREHOUSE_COUNT):
            rows.append(
                {
                    "biz_id": f"BIZ{i + 1:03d}",
                    "git_repo": f"warehouse-repo-{i + 1:02d}",
                }
            )
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_stores(self, num_stores):
        rows = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one relevant high-value store.
                a_value_type = "High Value"
                private_domain_type = RELEVANT_PRIVATE_DOMAIN_TYPES[0]
            else:
                a_value_type = "High Value" if self.rng.random() < 0.5 else "Normal"
                if self.rng.random() < 0.7:
                    private_domain_type = self.py_rng.choice(RELEVANT_PRIVATE_DOMAIN_TYPES)
                else:
                    private_domain_type = self.py_rng.choice(PRIVATE_DOMAIN_TYPES)

            # Some brand names are intentionally missing to exercise cleansing.
            brand_name = None if self.rng.random() < 0.1 else self.py_rng.choice(BRANDS)
            opening_date = self.now - timedelta(days=int(self.rng.integers(400, 1500)))

            rows.append(
                {
                    "store_key": i + 1,
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand_name,
                    "org_path": self.py_rng.choice(ORG_PATHS),
                    "private_domain_type": private_domain_type,
                    "a_value_type": a_value_type,
                    "opening_date": pd.Timestamp(opening_date),
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        n_stores = len(store_df)
        store_idx = self.rng.integers(0, n_stores, size=num_sales)
        covered = min(n_stores, num_sales)
        store_idx[:covered] = np.arange(covered)  # every store gets at least one sale

        # The first sale of each covered store is kept clean so that every
        # store with sales has at least one valid transaction.
        protected = np.zeros(num_sales, dtype=bool)
        protected[:covered] = True

        store_keys = store_df["store_key"].to_numpy()[store_idx]
        opening_dates = pd.to_datetime(store_df["opening_date"].to_numpy()[store_idx])

        avail_days = np.array(
            [max(3, (self.now - pd.Timestamp(d)).days) for d in opening_dates], dtype=float
        )
        offsets = (self.rng.random(num_sales) * (avail_days - 2)).astype(int) + 1
        trans_dates = pd.DatetimeIndex(opening_dates) + pd.to_timedelta(offsets, unit="D")

        # A small share of records predate the store opening (outliers to remove).
        early_mask = (self.rng.random(num_sales) < 0.02) & ~protected
        trans_dates = trans_dates.where(
            ~early_mask, pd.DatetimeIndex(opening_dates) - pd.Timedelta(days=30)
        )

        amounts = np.round(self.rng.uniform(50, 5000, num_sales), 2)
        # Non-positive amounts (outliers) and NULL amounts (missing values).
        neg_mask = (self.rng.random(num_sales) < 0.03) & ~protected
        amounts = np.where(neg_mask, -amounts, amounts).astype(float)
        null_mask = (self.rng.random(num_sales) < 0.03) & ~protected
        amounts = np.where(null_mask, np.nan, amounts)

        biz_ids = warehouse_df["biz_id"].to_numpy()[
            self.rng.integers(0, len(warehouse_df), size=num_sales)
        ]

        sales_df = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans_dates).normalize(),
                "store_key": store_keys,
                "amount": amounts,
                "biz_id": biz_ids,
            },
            columns=SALES_COLUMNS,
        )

        # Inject duplicate records for the deduplication step.
        dup_count = max(1, num_sales // 25)
        dup_idx = self.rng.choice(num_sales, size=min(dup_count, num_sales), replace=False)
        sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx]], ignore_index=True)

        sales_df = sales_df.iloc[self.rng.permutation(len(sales_df))].reset_index(drop=True)
        return sales_df
