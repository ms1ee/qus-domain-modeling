"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


BRANDS = [
    "Luxe Atelier",
    "Maison Veda",
    "Aurora Jewels",
    "Noble Timepiece",
    "Velvet Couture",
    "Crest Leather",
]

ORG_PATHS = [
    "East China/Shanghai/Flagship Ops",
    "North China/Beijing/Retail Ops",
    "South China/Shenzhen/Regional Ops",
    "West China/Chengdu/Store Ops",
]

PRIVATE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise Partner",
]

A_VALUE_TYPES = ["High Value", "Normal Value"]

WAREHOUSE_ROWS = [
    ("BIZ001", "repo-east-wh"),
    ("BIZ002", "repo-north-wh"),
    ("BIZ003", "repo-south-wh"),
    ("BIZ004", "repo-west-wh"),
    ("BIZ005", "repo-central-wh"),
]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
    ]
    SALES_COLUMNS = ["trans_date", "store_key", "biz_id", "amount"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        now = datetime.now()
        today = pd.Timestamp(now.date())
        warehouse_df = self._build_warehouse_table()
        store_df = self._build_store_table(int(num_stores), today)
        sales_df = self._build_sales_table(store_df, warehouse_df, int(num_sales), today)
        return store_df, sales_df, warehouse_df

    def _build_warehouse_table(self):
        return pd.DataFrame(WAREHOUSE_ROWS, columns=self.WAREHOUSE_COLUMNS)

    def _build_store_table(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            brand = BRANDS[i % len(BRANDS)]
            if self.rng.random() < 0.1:
                brand = None  # missing brand, to be filled during cleansing
            opening = today - pd.Timedelta(days=int(self.rng.integers(400, 1200)))
            rows.append(
                {
                    "store_key": f"SK{i + 1:06d}",
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": ORG_PATHS[i % len(ORG_PATHS)],
                    "private_domain_type": PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)],
                    "a_value_type": "High Value" if i % 4 != 3 else "Normal Value",
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"]).dt.normalize()
        return store_df

    def _build_sales_table(self, store_df, warehouse_df, num_sales, today):
        if store_df.empty or num_sales <= 0:
            return pd.DataFrame(columns=self.SALES_COLUMNS)

        keys = store_df["store_key"].tolist()
        openings = dict(zip(store_df["store_key"], store_df["opening_date"]))
        biz_ids = warehouse_df["biz_id"].tolist()
        window_start = today - pd.Timedelta(days=730)

        rows = []
        for _ in range(num_sales):
            sk = keys[int(self.rng.integers(0, len(keys)))]
            opening = openings[sk]
            start = max(opening, window_start)
            span = max((today - start).days, 1)
            trans_date = start + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            amount = round(float(self.rng.uniform(50, 5000)), 2)

            r = self.rng.random()
            if r < 0.03:
                amount = np.nan  # NULL amount
            elif r < 0.06:
                amount = 0.0 if self.rng.random() < 0.5 else -abs(amount)  # abnormal amount
            elif r < 0.09:
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 30)))  # before opening

            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": sk,
                    "biz_id": biz_ids[int(self.rng.integers(0, len(biz_ids)))],
                    "amount": amount,
                }
            )

        sales_df = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        # add a few duplicated rows to exercise deduplication
        seed = int(self.rng.integers(0, 2**31 - 1))
        dups = sales_df.sample(frac=0.03, random_state=seed)
        sales_df = pd.concat([sales_df, dups], ignore_index=True)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"]).dt.normalize()
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df
