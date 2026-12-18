"""Simulated multi-source data generation for high-value store analytics."""

import math
from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Avenue",
    "Aurora Jewelry",
    "Velvet Watch",
    "Maison Noir",
    "Crystal Bloom",
    "Regal Leather",
]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/East/Nanjing",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]
PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "App Membership",
]
HIGH_VALUE = "High Value"
NORMAL_VALUE = "Normal Value"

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


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as DataFrames."""

    def __init__(self, seed: int = 42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        today = pd.Timestamp(datetime.now()).normalize()

        warehouse_df = self._build_warehouses(num_stores)
        store_df = self._build_stores(num_stores, today)
        sales_df = self._build_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _build_warehouses(self, num_stores):
        count = min(5, max(2, num_stores))
        return pd.DataFrame(
            {
                "biz_id": [f"BIZ{i + 1:03d}" for i in range(count)],
                "git_repo": [f"wh-repo-{i + 1:02d}" for i in range(count)],
            },
            columns=WAREHOUSE_COLUMNS,
        )

    def _build_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            brand = BRANDS[int(self.rng.integers(len(BRANDS)))]
            if self.rng.random() < 0.08:
                brand = None  # missing brand, filled during cleansing
            opening = today - pd.Timedelta(days=int(self.rng.integers(400, 1500)))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": ORG_PATHS[int(self.rng.integers(len(ORG_PATHS)))],
                    "private_domain_type": PRIVATE_DOMAIN_TYPES[
                        int(self.rng.integers(len(PRIVATE_DOMAIN_TYPES)))
                    ],
                    "a_value_type": HIGH_VALUE if i % 2 == 0 else NORMAL_VALUE,
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _build_sales(self, store_df, warehouse_df, num_sales, today):
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        openings = pd.to_datetime(store_df["opening_date"]).tolist()
        keys = store_df["store_key"].tolist()
        high_idx = [i for i, t in enumerate(store_df["a_value_type"]) if t == HIGH_VALUE]
        all_idx = list(range(len(store_df)))
        biz_ids = warehouse_df["biz_id"].tolist()

        rows = []
        for _ in range(num_sales):
            pool = high_idx if (high_idx and self.rng.random() < 0.8) else all_idx
            idx = pool[int(self.rng.integers(len(pool)))]
            opening = openings[idx]
            span = max((today - opening).days, 0)
            trans = opening + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            base = float(self.rng.uniform(50, 2000))
            seasonal = 1 + 0.3 * math.sin(2 * math.pi * trans.month / 12)
            amount = round(base * seasonal, 2)
            biz = biz_ids[int(self.rng.integers(len(biz_ids)))]

            # Inject abnormal records for cleansing.
            roll = self.rng.random()
            if roll < 0.03:
                amount = np.nan  # NULL amount
            elif roll < 0.06:
                amount = -round(base, 2) if self.rng.random() < 0.5 else 0.0
            elif roll < 0.09:
                trans = opening - pd.Timedelta(days=int(self.rng.integers(1, 60)))

            rows.append(
                {
                    "trans_date": trans,
                    "store_key": keys[idx],
                    "amount": amount,
                    "biz_id": biz,
                }
            )

        # Inject duplicated transactions for deduplication.
        dup_count = int(num_sales * 0.05)
        for _ in range(dup_count):
            rows.append(dict(rows[int(self.rng.integers(len(rows)))]))

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        order = self.rng.permutation(len(df))
        df = df.iloc[order].reset_index(drop=True)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
