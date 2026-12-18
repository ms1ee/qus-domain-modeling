"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from datetime import datetime

import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRAND_NAMES = ["Luxora", "Aurelia", "Noblessa", "Maison Vert", "Prestige Lane"]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Guangzhou",
        "HQ/West/Chengdu",
    ]
    DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    VALUE_TYPES = ["High", "Medium", "Low"]
    VALUE_TYPE_WEIGHTS = [0.6, 0.25, 0.15]
    NUM_WAREHOUSES = 4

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

    def __init__(self, seed=42):
        self.seed = seed
        self._rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())
        warehouse_df = self._generate_warehouses()
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df)
        return store_df, sales_df, warehouse_df

    def _generate_warehouses(self):
        rows = [
            {"biz_id": f"BIZ{i:03d}", "git_repo": f"wh-repo-{i:02d}"}
            for i in range(1, self.NUM_WAREHOUSES + 1)
        ]
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one store that passes the high-value filter.
                value_type = "High"
                domain = "Headquarters Direct"
            else:
                value_type = self._rng.choices(
                    self.VALUE_TYPES, weights=self.VALUE_TYPE_WEIGHTS, k=1
                )[0]
                domain = self._rng.choice(self.DOMAIN_TYPES)
            brand = None if self._rng.random() < 0.1 else self._rng.choice(self.BRAND_NAMES)
            opening_offset = self._rng.randint(365, 365 * 6)
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"ST{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self._rng.choice(self.ORG_PATHS),
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": today - pd.Timedelta(days=opening_offset),
                }
            )
        df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_sales(self, num_sales, store_df, warehouse_df):
        store_keys = store_df["store_key"].tolist()
        openings = dict(zip(store_df["store_key"], store_df["opening_date"]))
        today = pd.Timestamp(datetime.now().date())
        biz_ids = warehouse_df["biz_id"].tolist()
        n_stores = len(store_keys)

        rows = []
        for j in range(num_sales):
            idx = j if j < n_stores else self._rng.randrange(n_stores)
            store_key = store_keys[idx]
            opening = openings[store_key]
            span = max((today - opening).days, 0)
            trans_date = opening + pd.Timedelta(days=self._rng.randint(0, span))
            amount = round(self._rng.uniform(50.0, 1500.0), 2)
            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store_key,
                    "biz_id": self._rng.choice(biz_ids),
                    "amount": amount,
                }
            )

        # Inject dirty records to exercise cleansing rules.
        for row_idx in range(len(rows)):
            r = self._rng.random()
            row = rows[row_idx]
            if r < 0.05:
                row["amount"] = None  # NULL amount
            elif r < 0.08:
                if row["amount"] is not None:
                    row["amount"] = -abs(row["amount"])  # non-positive amount
            elif r < 0.10:
                opening = openings[row["store_key"]]
                row["trans_date"] = opening - pd.Timedelta(days=self._rng.randint(1, 30))
            elif r < 0.13 and row_idx > 0:
                # Duplicate of an earlier transaction (same biz_id + trans_date + store).
                rows[row_idx] = dict(rows[self._rng.randrange(row_idx)])

        df = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
