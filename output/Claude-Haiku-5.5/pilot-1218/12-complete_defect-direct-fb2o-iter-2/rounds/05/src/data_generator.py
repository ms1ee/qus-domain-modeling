"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxora",
    "Maison Verde",
    "Aurelia",
    "Nordic Pearl",
    "Velvet Oak",
    "Sakura Atelier",
    "Crimson Vale",
    "Orion Luxe",
]

ORG_PATHS = [
    "HQ/East/Shanghai/Flagship",
    "HQ/East/Hangzhou/Mall",
    "HQ/North/Beijing/Plaza",
    "HQ/South/Shenzhen/Center",
    "HQ/West/Chengdu/Outlet",
    "HQ/Central/Wuhan/Store",
]

PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "App Membership",
    "Douyin Store",
]

OTHER_VALUE_TYPES = ["Normal Value", "Low Value"]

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
    """Creates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def _choice(self, seq):
        return seq[int(self.rng.integers(0, len(seq)))]

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        now = pd.Timestamp(datetime.now()).normalize()

        store_df = self._generate_stores(num_stores, now)
        warehouse_df = self._generate_warehouses(num_stores)
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df, now)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, now):
        rows = []
        for i in range(num_stores):
            key = i + 1
            # Roughly half of the stores are High Value so the pipeline has data.
            if i % 2 == 0:
                value_type = "High Value"
            else:
                value_type = self._choice(OTHER_VALUE_TYPES)
            brand = None if self.rng.random() < 0.1 else self._choice(BRAND_NAMES)
            opening = now - pd.Timedelta(days=int(self.rng.integers(60, 1500)))
            rows.append(
                {
                    "store_key": key,
                    "store_id": f"S{key:05d}",
                    "brand_name": brand,
                    "org_path": self._choice(ORG_PATHS),
                    "private_domain_type": self._choice(PRIVATE_DOMAIN_TYPES),
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self, num_stores):
        num_biz = max(1, num_stores // 3)
        rows = []
        for idx in range(1, num_biz + 1):
            rows.append(
                {
                    "biz_id": f"BIZ{idx:03d}",
                    "git_repo": f"WH-{idx:03d}-{self._choice(['EAST', 'NORTH', 'SOUTH', 'WEST'])}",
                }
            )
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, num_sales, store_df, warehouse_df, now):
        window_start = now - pd.Timedelta(days=365)
        opening_map = dict(zip(store_df["store_key"], store_df["opening_date"]))
        store_keys = list(store_df["store_key"])
        biz_ids = list(warehouse_df["biz_id"])

        rows = []
        for _ in range(num_sales):
            key = int(store_keys[int(self.rng.integers(0, len(store_keys)))])
            opening = opening_map[key]
            start = max(opening, window_start)
            span = max(0, (now - start).days)
            trans = start + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            amount = round(float(self.rng.uniform(200, 30000)), 2)

            # Inject a small share of dirty records for cleansing logic.
            r = self.rng.random()
            if r < 0.03:
                amount = None
            elif r < 0.06:
                amount = -amount if self.rng.random() < 0.5 else 0.0
            elif r < 0.09:
                trans = opening - pd.Timedelta(days=int(self.rng.integers(1, 31)))

            rows.append(
                {
                    "trans_date": trans,
                    "store_key": key,
                    "amount": amount,
                    "biz_id": self._choice(biz_ids),
                }
            )

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
