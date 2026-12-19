"""Simulated data generator for high-value retail store operations analytics."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewelry",
        "Maison Verde",
        "Noble Watch",
        "Velvet Cosmetics",
        "Crest Leather",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "WeChat Mini Program",
        "Mobile App",
        "Official Account",
        "Enterprise WeCom",
    ]
    REGIONS = ["East", "South", "North", "West"]
    NON_HIGH_VALUE_TYPES = ["Standard Value", "Potential Value"]
    NUM_BIZ_IDS = 5

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        if num_stores <= 0:
            raise ValueError("num_stores must be positive")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")
        store_df = self._generate_stores(int(num_stores))
        sales_df = self._generate_sales(store_df, int(num_sales))
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores):
        today = datetime.now().date()
        rows = []
        for i in range(num_stores):
            opening = pd.Timestamp(today) - pd.Timedelta(days=int(self.rng.integers(365, 1095)))
            brand = self.BRANDS[i % len(self.BRANDS)]
            if self.rng.random() < 0.05:
                brand = None  # missing brand, to be filled during cleansing
            region = self.REGIONS[int(self.rng.integers(len(self.REGIONS)))]
            org_path = f"Group/{region}/City-{int(self.rng.integers(1, 6)):02d}/Mall-{i % 20 + 1:02d}"
            if i % 3 == 0:
                a_value_type = "High Value"
            else:
                a_value_type = self.NON_HIGH_VALUE_TYPES[int(self.rng.integers(len(self.NON_HIGH_VALUE_TYPES)))]
            rows.append(
                {
                    "store_key": f"SK{i + 1:06d}",
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": self.PRIVATE_DOMAIN_TYPES[
                        int(self.rng.integers(len(self.PRIVATE_DOMAIN_TYPES)))
                    ],
                    "opening_date": opening,
                    "a_value_type": a_value_type,
                }
            )
        return pd.DataFrame(rows)

    def _generate_sales(self, store_df, num_sales):
        today = pd.Timestamp(datetime.now().date())
        yesterday = today - pd.Timedelta(days=1)
        high = store_df[store_df["a_value_type"] == "High Value"]
        high_pool = high if len(high) else store_df

        rows = []
        for _ in range(num_sales):
            if self.rng.random() < 0.8:
                store = high_pool.iloc[int(self.rng.integers(len(high_pool)))]
            else:
                store = store_df.iloc[int(self.rng.integers(len(store_df)))]
            opening = pd.Timestamp(store["opening_date"])
            span = max(1, (yesterday - opening).days)
            trans_date = opening + pd.Timedelta(days=int(self.rng.integers(0, span)))
            if self.rng.random() < 0.02:
                # abnormal: transaction before the store opening date
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 30)))

            amount = round(float(self.rng.uniform(50, 5000)), 2)
            r = self.rng.random()
            if r < 0.02:
                amount = np.nan  # NULL amount
            elif r < 0.03:
                amount = 0.0  # abnormal non-positive amount

            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store["store_key"],
                    "store_id": store["store_id"],
                    "amount": amount,
                    "biz_id": f"BIZ{int(self.rng.integers(1, self.NUM_BIZ_IDS + 1)):03d}",
                }
            )

        sales_df = pd.DataFrame(rows, columns=["trans_date", "store_key", "store_id", "amount", "biz_id"])
        if len(sales_df) > 0:
            dup_count = max(1, int(len(sales_df) * 0.03))
            dup_idx = self.rng.integers(0, len(sales_df), size=dup_count)
            sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx]], ignore_index=True)
        return sales_df

    def _generate_warehouses(self):
        rows = []
        for k in range(1, self.NUM_BIZ_IDS + 1):
            rows.append({"biz_id": f"BIZ{k:03d}", "git_repo": f"repo-wh-{k:02d}"})
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])
