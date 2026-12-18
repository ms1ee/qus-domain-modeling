"""Simulated multi-source data generator for high-value retail store analytics."""
from datetime import datetime

import numpy as np
import pandas as pd

PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
A_VALUE_TYPES = ["High Value", "Standard Value"]
BRAND_NAMES = ["Luxe Atelier", "Maison Verde", "Aurora Jewels", "Noble Timepiece", "Velvet Crest"]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/East/Hangzhou",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]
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
    """Generates simulated store, sales detail and warehouse tables as DataFrames."""

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers.")
        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(int(num_sales), store_df, warehouse_df)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        today = pd.Timestamp(datetime.now().date())
        rows = []
        for i in range(num_stores):
            key = i + 1
            if i == 0:
                a_value, private_type = "High Value", "Headquarters Direct"
            elif i == 1:
                a_value, private_type = "High Value", "Regional Focus"
            else:
                a_value = A_VALUE_TYPES[0] if self.rng.random() < 0.5 else A_VALUE_TYPES[1]
                private_type = PRIVATE_DOMAIN_TYPES[int(self.rng.integers(len(PRIVATE_DOMAIN_TYPES)))]
            brand = BRAND_NAMES[int(self.rng.integers(len(BRAND_NAMES)))]
            if self.rng.random() < 0.1:
                brand = None  # simulate missing brand names
            org_path = ORG_PATHS[int(self.rng.integers(len(ORG_PATHS)))]
            days_open = int(self.rng.integers(365 * 2, 365 * 5))
            opening = today - pd.Timedelta(days=days_open)
            rows.append(
                {
                    "store_key": key,
                    "store_id": f"S{key:05d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_type,
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self):
        rows = [
            {"biz_id": f"BIZ{i:03d}", "git_repo": f"warehouse-repo-{i:02d}"}
            for i in range(1, 6)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, num_sales, store_df, warehouse_df):
        today = pd.Timestamp(datetime.now().date())
        keys = store_df["store_key"].tolist()
        openings = dict(zip(store_df["store_key"], store_df["opening_date"]))
        biz_ids = warehouse_df["biz_id"].tolist()
        rows = []
        for i in range(num_sales):
            # Every store receives at least one transaction when possible.
            if i < len(keys):
                key = keys[i]
            else:
                key = keys[int(self.rng.integers(len(keys)))]
            opening = openings[key]
            span = max((today - opening).days, 1)
            trans_date = opening + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            amount = round(float(self.rng.uniform(50, 3000)), 2)
            biz_id = biz_ids[int(self.rng.integers(len(biz_ids)))]

            r = self.rng.random()
            if r < 0.05:
                amount = None  # NULL amount
            elif r < 0.08:
                amount = 0.0 if self.rng.random() < 0.5 else -round(amount / 10, 2)  # abnormal amount
            elif r < 0.11:
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 60)))  # before opening
            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": key,
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

        # Inject duplicate records sharing (biz_id, trans_date, store_key).
        num_dups = max(1, num_sales // 20)
        for _ in range(num_dups):
            src = rows[int(self.rng.integers(len(rows)))]
            dup = dict(src)
            if dup["amount"] is not None and not pd.isna(dup["amount"]):
                dup["amount"] = round(float(self.rng.uniform(50, 3000)), 2)
            rows.append(dup)

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
