"""Simulated multi-source data generation for high-value retail store analytics."""
import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Lumiere",
        "Aurora Home",
        "Velvet Atelier",
        "Nordic Pure",
        "Golden Stitch",
        "Sakura Tea",
    ]
    ORG_PATHS = [
        "East China/Shanghai/Downtown",
        "East China/Hangzhou/Westlake",
        "North China/Beijing/Chaoyang",
        "South China/Shenzhen/Nanshan",
        "West China/Chengdu/Jinjiang",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "Membership App",
    ]
    VALUE_TYPES = ["Normal Value", "Low Value"]
    NUM_WAREHOUSES = 5
    HIGH_VALUE_RATIO_SALES = 0.8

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

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)
        self._py_rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0 or num_sales <= 0:
            raise ValueError("num_stores and num_sales must be positive integers")

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        rows = []
        for i in range(num_stores):
            # Every second store is a High Value store, so at least one always exists.
            if i % 2 == 0:
                value_type = "High Value"
            else:
                value_type = self._py_rng.choice(self.VALUE_TYPES)

            # Some brand names are missing or empty to exercise cleansing.
            roll = self._py_rng.random()
            if roll < 0.10:
                brand = None
            elif roll < 0.15:
                brand = ""
            else:
                brand = self._py_rng.choice(self.BRANDS)

            opening = datetime(2018, 1, 1) + timedelta(days=self._py_rng.randint(0, 3 * 365))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self._py_rng.choice(self.ORG_PATHS),
                    "private_domain_type": self._py_rng.choice(self.PRIVATE_DOMAIN_TYPES),
                    "a_value_type": value_type,
                    "opening_date": pd.Timestamp(opening),
                }
            )
        return pd.DataFrame(rows, columns=self.STORE_COLUMNS)

    def _generate_warehouses(self):
        rows = [
            {
                "biz_id": f"BIZ{i + 1:03d}",
                "git_repo": f"https://git.example.com/warehouse/wh-{i + 1:03d}.git",
            }
            for i in range(self.NUM_WAREHOUSES)
        ]
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        stores = store_df.to_dict("records")
        high_stores = [s for s in stores if s["a_value_type"] == "High Value"]
        biz_ids = warehouse_df["biz_id"].tolist()
        today = pd.Timestamp(datetime.now().date())

        rows = []
        while len(rows) < num_sales:
            if high_stores and self._py_rng.random() < self.HIGH_VALUE_RATIO_SALES:
                store = self._py_rng.choice(high_stores)
            else:
                store = self._py_rng.choice(stores)

            opening = pd.Timestamp(store["opening_date"]).normalize()
            span = max((today - opening).days, 1)
            trans_date = opening + pd.Timedelta(days=self._py_rng.randint(0, span))
            amount = round(self._py_rng.uniform(50.0, 3000.0), 2)
            biz_id = self._py_rng.choice(biz_ids)

            # Inject dirty records for cleansing: NULL amount, non-positive amount,
            # and transactions dated before the store opening date.
            roll = self._py_rng.random()
            if roll < 0.05:
                amount = None
            elif roll < 0.08:
                if self._py_rng.random() < 0.5:
                    amount = 0.0
                else:
                    amount = -round(self._py_rng.uniform(1.0, 500.0), 2)
            elif roll < 0.11:
                trans_date = opening - pd.Timedelta(days=self._py_rng.randint(1, 60))

            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

            # Occasionally duplicate the previous record to exercise deduplication.
            if len(rows) < num_sales and self._py_rng.random() < 0.05:
                rows.append(dict(rows[-1]))

        sales_df = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        order = self._rng.permutation(len(sales_df))
        return sales_df.iloc[order].reset_index(drop=True)
