"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


HIGH_VALUE_TYPE = "High Value"
OTHER_VALUE_TYPES = ["Standard Value", "Basic Value"]
DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner", "Online Affiliate"]
BRANDS = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Maison Verde",
    "Crown Timepiece",
    "Velvet Bloom",
    "Noir Couture",
]
REGIONS = ["North", "South", "East", "West"]
CITIES = ["Metro A", "Metro B", "Metro C", "Metro D"]
NUM_WAREHOUSES = 5
DIRTY_RATIO = 0.03


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self._rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        now = datetime.now()
        warehouse_df = self._generate_warehouses()
        store_df = self._generate_stores(num_stores, now)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, now)
        return store_df, sales_df, warehouse_df

    def _generate_warehouses(self):
        rows = []
        for j in range(NUM_WAREHOUSES):
            rows.append({
                "biz_id": f"BG{j + 1:03d}",
                "git_repo": f"warehouse-{j + 1:02d}",
            })
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_stores(self, num_stores, now):
        rows = []
        for i in range(num_stores):
            if i == 0:
                a_value = HIGH_VALUE_TYPE
                domain = "Headquarters Direct"
            else:
                a_value = HIGH_VALUE_TYPE if self._rng.random() < 0.5 else self._rng.choice(OTHER_VALUE_TYPES)
                domain = self._rng.choice(DOMAIN_TYPES)
            brand = None if self._rng.random() < 0.1 else self._rng.choice(BRANDS)
            region = self._rng.choice(REGIONS)
            city = self._rng.choice(CITIES)
            store_id = f"ST{i + 1:05d}"
            days_ago = self._rng.randint(365, 1095)
            opening = pd.Timestamp((now - timedelta(days=days_ago)).date())
            rows.append({
                "store_key": f"SK{i + 1:05d}",
                "store_id": store_id,
                "brand_name": brand,
                "org_path": f"{region}/{city}/{store_id}",
                "private_domain_type": domain,
                "a_value_type": a_value,
                "opening_date": opening,
            })
        store_df = pd.DataFrame(rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_sales(self, store_df, warehouse_df, num_sales, now):
        n = len(store_df)
        biz_ids = warehouse_df["biz_id"].tolist()
        rows = []
        for i in range(num_sales):
            # Round-robin first so every store receives sales, then random assignment.
            idx = i if i < n else self._rng.randrange(n)
            store = store_df.iloc[idx]
            opening = pd.Timestamp(store["opening_date"])
            span = max(0, (now - opening).days - 1)
            trans_date = opening + pd.Timedelta(days=self._rng.randint(0, span))
            rows.append({
                "trans_date": trans_date.normalize(),
                "store_key": store["store_key"],
                "store_id": store["store_id"],
                "amount": round(self._rng.uniform(50.0, 5000.0), 2),
                "biz_id": self._rng.choice(biz_ids),
            })

        sales_df = pd.DataFrame(rows, columns=["trans_date", "store_key", "store_id", "amount", "biz_id"])
        sales_df = self._inject_dirty_records(sales_df)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df.reset_index(drop=True)

    def _inject_dirty_records(self, sales_df):
        """Adds a small share of NULL amounts, non-positive amounts and duplicate rows."""
        total = len(sales_df)
        k = int(total * DIRTY_RATIO)
        if k == 0:
            return sales_df
        positions = list(range(total))
        self._rng.shuffle(positions)
        null_idx = positions[:k]
        neg_idx = positions[k:2 * k]
        dup_idx = positions[2 * k:3 * k]

        sales_df = sales_df.copy()
        sales_df["amount"] = sales_df["amount"].astype(float)
        sales_df.loc[null_idx, "amount"] = np.nan
        sales_df.loc[neg_idx, "amount"] = -sales_df.loc[neg_idx, "amount"]
        duplicates = sales_df.iloc[dup_idx].copy()
        sales_df = pd.concat([sales_df, duplicates], ignore_index=True)
        return sales_df
