"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Crystal Maison",
        "Aurora Jewels",
        "Velvet Timepiece",
        "Noble Leather",
        "Azure Couture",
    ]
    ORG_PATHS = [
        "East China/Shanghai/Flagship",
        "East China/Hangzhou/Mall",
        "North China/Beijing/Central",
        "South China/Shenzhen/Outlet",
        "West China/Chengdu/Plaza",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "App",
        "Offline POS",
    ]
    # Types that are considered relevant for high-value store analysis.
    RELEVANT_PRIVATE_DOMAIN_TYPES = [
        "Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "App",
    ]
    VALUE_TYPES = ["High Value", "Standard Value"]
    HIGH_VALUE = "High Value"
    STANDARD_VALUE = "Standard Value"

    WAREHOUSES = [
        ("BIZ001", "wh-east-shanghai-01"),
        ("BIZ002", "wh-east-hangzhou-02"),
        ("BIZ003", "wh-north-beijing-03"),
        ("BIZ004", "wh-south-shenzhen-04"),
        ("BIZ005", "wh-west-chengdu-05"),
    ]

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def _choice(self, items):
        return items[int(self.rng.integers(0, len(items)))]

    def _valid_trans_date(self, opening, today):
        span = int((today - opening).days)
        offset = int(self.rng.integers(0, span + 1))
        return opening + pd.Timedelta(days=offset)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now()).normalize()

        # ----- store dimension table -----
        stores = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one relevant high-value store.
                value_type = self.HIGH_VALUE
                private_type = self.RELEVANT_PRIVATE_DOMAIN_TYPES[0]
            else:
                value_type = self.HIGH_VALUE if self.rng.random() < 0.5 else self.STANDARD_VALUE
                private_type = self._choice(self.PRIVATE_DOMAIN_TYPES)
            brand = self._choice(self.BRANDS)
            if self.rng.random() < 0.1:
                brand = None  # missing brand, to be filled during cleansing
            opening = today - pd.Timedelta(days=int(self.rng.integers(60, 700)))
            stores.append(
                {
                    "store_key": i + 1,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self._choice(self.ORG_PATHS),
                    "private_domain_type": private_type,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(stores)

        # ----- warehouse information table -----
        warehouse_df = pd.DataFrame(
            self.WAREHOUSES, columns=["biz_id", "git_repo"]
        )

        # ----- sales detail table -----
        sales = []
        for _ in range(num_sales):
            store = stores[int(self.rng.integers(0, num_stores))]
            opening = store["opening_date"]
            biz_id = self._choice(self.WAREHOUSES)[0]
            is_high = store["a_value_type"] == self.HIGH_VALUE
            if is_high:
                amount = float(round(self.rng.uniform(500, 30000), 2))
            else:
                amount = float(round(self.rng.uniform(20, 3000), 2))

            r = self.rng.random()
            if r < 0.03:
                # NULL amount
                amount = np.nan
                trans_date = self._valid_trans_date(opening, today)
            elif r < 0.06:
                # abnormal amount (<= 0)
                amount = -float(round(self.rng.uniform(0, 500), 2))
                trans_date = self._valid_trans_date(opening, today)
            elif r < 0.09:
                # transaction before store opening date
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 60)))
            else:
                trans_date = self._valid_trans_date(opening, today)

            sales.append(
                {
                    "trans_date": trans_date,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

        sales_df = pd.DataFrame(sales, columns=["trans_date", "store_key", "amount", "biz_id"])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = sales_df["amount"].astype(float)
        sales_df = sales_df.sort_values("trans_date").reset_index(drop=True)

        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df, sales_df, warehouse_df
