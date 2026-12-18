"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Atelier",
    "Aurora Jewelry",
    "Maison Verde",
    "Noble Timepiece",
    "Crest Couture",
]
REGIONS = ["East", "South", "North", "West"]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
NON_HIGH_VALUE_TYPES = ["Medium Value", "Low Value"]
BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)
        today = pd.Timestamp(datetime.now().date())

        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, num_sales, today)
        warehouse_df = self._generate_warehouse()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            # The first two stores are always high-value so that the pipeline
            # has eligible data even for very small simulations.
            if i < 2 or self._rng.random() < 0.7:
                a_value = "High Value"
            else:
                a_value = str(self._rng.choice(NON_HIGH_VALUE_TYPES))

            if i == 0:
                private = "Headquarters Direct"
            elif i == 1:
                private = "Regional Focus"
            else:
                private = str(self._rng.choice(PRIVATE_DOMAIN_TYPES))

            brand = str(self._rng.choice(BRANDS))
            if self._rng.random() < 0.1:
                brand = None  # simulated missing brand name

            region = str(self._rng.choice(REGIONS))
            org_path = f"{region}/City-{int(self._rng.integers(1, 20)):02d}/Store-{i + 1:04d}"
            opening = today - pd.Timedelta(days=int(self._rng.integers(900, 1200)))

            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private,
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(rows)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_sales(self, store_df, num_sales, today):
        rows = []
        for _ in range(num_sales):
            store = store_df.iloc[int(self._rng.integers(len(store_df)))]
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 1)
            trans_date = opening + pd.Timedelta(days=int(self._rng.integers(0, span)))
            amount = round(float(self._rng.uniform(20, 2000)), 2)
            biz_id = str(self._rng.choice(BIZ_IDS))

            # Inject dirty records for the cleansing stage.
            r = self._rng.random()
            if r < 0.05:
                amount = None  # NULL amount
            elif r < 0.08:
                amount = -amount  # negative amount
            elif r < 0.11:
                amount = 0.0  # zero amount
            elif r < 0.14:
                trans_date = opening - pd.Timedelta(days=int(self._rng.integers(1, 60)))

            rows.append(
                {
                    "store_key": store["store_key"],
                    "biz_id": biz_id,
                    "trans_date": trans_date.normalize(),
                    "amount": amount,
                }
            )

        df = pd.DataFrame(rows, columns=["store_key", "biz_id", "trans_date", "amount"])
        if not df.empty:
            # Inject duplicate records for the deduplication stage.
            dup_count = max(1, int(len(df) * 0.05))
            dup_idx = self._rng.choice(len(df), size=min(dup_count, len(df)), replace=False)
            df = pd.concat([df, df.iloc[dup_idx]], ignore_index=True)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"])
        return df

    def _generate_warehouse(self):
        rows = [
            {"biz_id": biz, "git_repo": f"wh-{biz.lower()}"}
            for biz in BIZ_IDS
        ]
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])
