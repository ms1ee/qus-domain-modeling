"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
NORMAL_VALUE_TYPE = "Normal Value"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
OTHER_PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat", "Community Group", "App Member"]
PRIVATE_DOMAIN_TYPES = RELEVANT_PRIVATE_DOMAIN_TYPES + OTHER_PRIVATE_DOMAIN_TYPES
BRAND_NAMES = [
    "Luxora",
    "Maison Aurel",
    "Velvet Crown",
    "Jade Atelier",
    "Noble Thread",
    "Orchid and Co",
]
REGIONS = {
    "East China": ["Shanghai", "Hangzhou", "Nanjing"],
    "North China": ["Beijing", "Tianjin", "Jinan"],
    "South China": ["Shenzhen", "Guangzhou", "Xiamen"],
}
NUM_WAREHOUSES = 5
HISTORY_DAYS = 730


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed: int = 42):
        self.rng = np.random.default_rng(seed)

    def _pick(self, options):
        return options[int(self.rng.integers(len(options)))]

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be positive")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            region = self._pick(list(REGIONS.keys()))
            city = self._pick(REGIONS[region])
            brand = self._pick(BRAND_NAMES)
            if self.rng.random() < 0.1:
                brand = None  # missing brand, filled during cleansing
            if i == 0:
                # Guarantee at least one relevant high-value store
                private_domain = RELEVANT_PRIVATE_DOMAIN_TYPES[0]
                value_type = HIGH_VALUE_TYPE
            else:
                private_domain = self._pick(PRIVATE_DOMAIN_TYPES)
                value_type = HIGH_VALUE_TYPE if self.rng.random() < 0.6 else NORMAL_VALUE_TYPE
            opening = today - pd.Timedelta(days=int(self.rng.integers(400, 1200)))
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": f"S{store_key:05d}",
                    "brand_name": brand,
                    "org_path": f"{region}/{city}/Store-{store_key:04d}",
                    "private_domain_type": private_domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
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

    def _generate_warehouses(self):
        rows = []
        for j in range(1, NUM_WAREHOUSES + 1):
            rows.append({"biz_id": f"BG{j:03d}", "git_repo": f"warehouse-{j:02d}-repo"})
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        n = len(store_df)
        store_keys = store_df["store_key"].tolist()
        openings = [pd.Timestamp(x) for x in store_df["opening_date"].tolist()]
        biz_ids = warehouse_df["biz_id"].tolist()
        history_start_limit = today - pd.Timedelta(days=HISTORY_DAYS)

        rows = []
        for i in range(num_sales):
            # First round-robin pass gives every store a clean transaction
            store_idx = i % n if i < n else int(self.rng.integers(n))
            opening = openings[store_idx]
            start = max(opening, history_start_limit)
            span = (today - start).days
            trans_date = start + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            amount = round(float(self.rng.uniform(50, 5000)), 2)

            if i >= n:
                r = self.rng.random()
                if r < 0.05:
                    amount = float("nan")  # NULL amount
                elif r < 0.09:
                    amount = 0.0 if self.rng.random() < 0.5 else -round(amount, 2)  # invalid amount
                elif r < 0.12:
                    trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 60)))  # before opening

            biz_id = self._pick(biz_ids)
            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store_keys[store_idx],
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

        sales_df = pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])
        if len(sales_df) > 0:
            sales_df = sales_df.iloc[self.rng.permutation(len(sales_df))].reset_index(drop=True)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"])
        return sales_df
