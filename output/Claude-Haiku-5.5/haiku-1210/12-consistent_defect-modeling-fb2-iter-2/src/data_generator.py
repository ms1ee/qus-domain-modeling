"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    SEED = 42
    BRANDS = [
        "Luxe Atelier",
        "Maison Crest",
        "Aurora Jewelry",
        "Velvet Timepiece",
        "Noble Leather",
        "Solace Beauty",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    NON_HIGH_VALUE_TYPES = ["Medium Value", "Low Value"]
    WAREHOUSES = [
        ("BIZ001", "wh-east-01"),
        ("BIZ002", "wh-north-02"),
        ("BIZ003", "wh-south-03"),
        ("BIZ004", "wh-west-04"),
    ]

    def __init__(self):
        self._rng = np.random.default_rng(self.SEED)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be a non-negative integer")

        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales)
        warehouse_df = pd.DataFrame(self.WAREHOUSES, columns=["biz_id", "git_repo"])
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        today = pd.Timestamp(datetime.now().date())
        rows = []
        for i in range(num_stores):
            if i == 0:
                value_type = "High Value"
                private_type = "Headquarters Direct"
            elif i == 1:
                value_type = "High Value"
                private_type = "Regional Focus"
            else:
                if self._rng.random() < 0.5:
                    value_type = "High Value"
                else:
                    value_type = str(self._rng.choice(self.NON_HIGH_VALUE_TYPES))
                private_type = str(self._rng.choice(self.PRIVATE_DOMAIN_TYPES))

            brand = str(self._rng.choice(self.BRANDS))
            if self._rng.random() < 0.1:
                brand = None  # simulate missing brand information
            org_path = str(self._rng.choice(self.ORG_PATHS))
            opening_date = today - pd.Timedelta(days=int(self._rng.integers(365, 1096)))

            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_type,
                    "a_value_type": value_type,
                    "opening_date": pd.Timestamp(opening_date),
                }
            )
        return pd.DataFrame(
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

    def _generate_sales(self, store_df, num_sales):
        today = pd.Timestamp(datetime.now().date())
        n_stores = len(store_df)
        guaranteed = min(num_sales, n_stores * 3)
        rows = []

        for k in range(num_sales):
            if k < guaranteed:
                idx = k % n_stores
            else:
                idx = int(self._rng.integers(0, n_stores))
            store = store_df.iloc[idx]
            opening = pd.Timestamp(store["opening_date"])

            span = max((today - opening).days, 0)
            trans_date = opening + pd.Timedelta(days=int(self._rng.integers(0, span + 1)))
            amount = round(float(self._rng.uniform(50, 5000)), 2)
            biz_id = self.WAREHOUSES[int(self._rng.integers(0, len(self.WAREHOUSES)))][0]

            # Inject dirty records (only after the guaranteed clean rows)
            if k >= guaranteed and self._rng.random() < 0.08:
                issue = int(self._rng.integers(0, 3))
                if issue == 0:
                    amount = np.nan
                elif issue == 1:
                    amount = -abs(amount)
                else:
                    trans_date = opening - pd.Timedelta(days=int(self._rng.integers(1, 31)))

            rows.append(
                {
                    "store_key": store["store_key"],
                    "store_id": store["store_id"],
                    "trans_date": pd.Timestamp(trans_date),
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

            # Inject occasional duplicate records
            if k >= guaranteed and self._rng.random() < 0.03:
                rows.append(dict(rows[-1]))

        sales_df = pd.DataFrame(
            rows, columns=["store_key", "store_id", "trans_date", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df
