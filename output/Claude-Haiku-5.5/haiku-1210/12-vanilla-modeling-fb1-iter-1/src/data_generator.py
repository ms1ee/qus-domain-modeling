"""Simulated multi-source data generation for the high-value store analytics tool."""

from datetime import timedelta

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Maison Verde",
    "Nova Watch Co",
    "Crest Leather",
]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/North/Beijing",
    "HQ/South/Guangzhou",
    "HQ/West/Chengdu",
]
PRIVATE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise Partner",
]
BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp.now().normalize()
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, num_sales, today)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(1, num_stores + 1):
            brand = None if self._rng.random() < 0.1 else BRANDS[self._rng.integers(len(BRANDS))]
            # Every third store is a normal (non high-value) store.
            a_value_type = "Normal" if i % 3 == 0 else "High Value"
            opening = today - timedelta(days=int(self._rng.integers(200, 1000)))
            rows.append(
                {
                    "store_key": i,
                    "store_id": f"S{i:05d}",
                    "brand_name": brand,
                    "org_path": ORG_PATHS[(i - 1) % len(ORG_PATHS)],
                    "private_domain_type": PRIVATE_DOMAIN_TYPES[(i - 1) % len(PRIVATE_DOMAIN_TYPES)],
                    "a_value_type": a_value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(rows)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_sales(self, store_df, num_sales, today):
        records = []
        store_records = store_df.to_dict("records")
        n_stores = len(store_records)
        for j in range(num_sales):
            store = store_records[j % n_stores]
            opening = pd.Timestamp(store["opening_date"])
            span_days = max(1, (today - opening).days)

            if self._rng.random() < 0.03:
                # Simulated outlier: transaction before the store opening date.
                trans_date = opening - timedelta(days=int(self._rng.integers(1, 31)))
            else:
                trans_date = opening + timedelta(days=int(self._rng.integers(0, span_days + 1)))

            r = self._rng.random()
            if r < 0.03:
                amount = np.nan  # NULL amount
            elif r < 0.05:
                amount = -round(float(self._rng.uniform(10, 500)), 2)  # abnormal negative amount
            else:
                amount = round(float(self._rng.uniform(200, 4000)), 2)

            records.append(
                {
                    "trans_date": pd.Timestamp(trans_date),
                    "store_key": int(store["store_key"]),
                    "amount": amount,
                    "biz_id": BIZ_IDS[self._rng.integers(len(BIZ_IDS))],
                }
            )
        sales_df = pd.DataFrame(
            records, columns=["trans_date", "store_key", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df

    def _generate_warehouses(self):
        rows = [
            {"biz_id": biz, "git_repo": f"wh-{biz[-3:]}-main"}
            for biz in BIZ_IDS
        ]
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])
