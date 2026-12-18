"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_LABEL = "High Value"
LOW_VALUE_LABEL = "Low Value"
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
BRAND_NAMES = [
    "Luxe Atelier",
    "Maison Aurora",
    "Celestia Jewelry",
    "Velvet Horizon",
    "Noble Crest",
    "Opal & Oak",
]
ORG_PATHS = [
    "East Region/Shanghai/Flagship",
    "East Region/Hangzhou/Mall",
    "North Region/Beijing/Central",
    "South Region/Shenzhen/Downtown",
    "West Region/Chengdu/Plaza",
]
WAREHOUSE_BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.py_rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        warehouse_df = self._generate_warehouse()
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_warehouse(self):
        rows = [
            {"biz_id": biz_id, "git_repo": f"wh-repo-{idx:02d}"}
            for idx, biz_id in enumerate(WAREHOUSE_BIZ_IDS, start=1)
        ]
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_stores(self, num_stores):
        today = pd.Timestamp(datetime.now().date())
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            # Roughly three quarters of stores are high value; store 0 is always high value.
            a_value_type = HIGH_VALUE_LABEL if i % 4 != 3 else LOW_VALUE_LABEL
            private_domain_type = PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)]
            # Some brand names are left empty to exercise the default-fill cleansing rule.
            brand_name = None if i % 4 == 2 else BRAND_NAMES[i % len(BRAND_NAMES)]
            opening_offset = int(self.rng.integers(365 * 2, 365 * 6))
            opening_date = today - pd.Timedelta(days=opening_offset)
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": f"S{store_key:04d}",
                    "brand_name": brand_name,
                    "org_path": ORG_PATHS[i % len(ORG_PATHS)],
                    "private_domain_type": private_domain_type,
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
                }
            )
        store_df = pd.DataFrame(
            rows,
            columns=[
                "store_key",
                "store_id",
                "brand_name",
                "org_path",
                "private_domain_type",
                "a_value_type",
                "opening_date",
            ],
        )
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        today = pd.Timestamp(datetime.now().date())
        num_stores = len(store_df)
        biz_ids = list(warehouse_df["biz_id"])
        rows = []
        for i in range(num_sales):
            store = store_df.iloc[i % num_stores]
            opening = pd.Timestamp(store["opening_date"])
            span_days = max((today - opening).days, 0)
            offset = int(self.rng.integers(0, span_days + 1))
            trans_date = opening + pd.Timedelta(days=offset)
            amount = round(float(self.rng.uniform(20, 5000)), 2)
            if i % 25 == 24:
                amount = None  # NULL amount, removed during cleansing
            elif i % 30 == 29:
                amount = -abs(amount)  # abnormal amount, removed during cleansing
            biz_id = biz_ids[int(self.rng.integers(0, len(biz_ids)))]
            row = {
                "trans_date": trans_date,
                "store_key": int(store["store_key"]),
                "store_id": str(store["store_id"]),
                "amount": amount,
                "biz_id": biz_id,
            }
            if i % 40 == 39 and rows:
                # Create a duplicate of the previous composite key (biz_id + trans_date + store_id).
                prev = rows[-1]
                row["trans_date"] = prev["trans_date"]
                row["store_key"] = prev["store_key"]
                row["store_id"] = prev["store_id"]
                row["biz_id"] = prev["biz_id"]
            rows.append(row)
        sales_df = pd.DataFrame(
            rows, columns=["trans_date", "store_key", "store_id", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df
