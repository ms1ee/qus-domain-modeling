"""Simulated multi-source data generator for high-value store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BUSINESS_GROUPS = [
    ("BG001", "wh-east-01"),
    ("BG002", "wh-north-02"),
    ("BG003", "wh-south-03"),
    ("BG004", "wh-west-04"),
]
BRAND_NAMES = [
    "Luxe Atelier",
    "Maison Orla",
    "Aurum Boutique",
    "Velvet Crown",
    "Noble Thread",
]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
    "HQ/Central/Wuhan",
]
PRIVATE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise Partner",
    "Online Community",
]
A_VALUE_TYPES = ["High Value", "Medium Value", "Low Value"]
A_VALUE_WEIGHTS = [0.6, 0.25, 0.15]

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["store_key", "biz_id", "trans_date", "amount"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames.

        num_stores: number of stores to simulate.
        num_sales: total number of sales records to simulate (distributed across stores).
        """
        num_stores = max(1, int(num_stores))
        num_sales = max(1, int(num_sales))
        today = pd.Timestamp(datetime.now().date())

        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            opening = today - pd.Timedelta(days=int(self.rng.integers(400, 1500)))
            if i == 0:
                # Guarantee at least one store that passes the High Value filter.
                a_type = "High Value"
                domain_type = "Headquarters Direct"
            else:
                a_type = str(self.rng.choice(A_VALUE_TYPES, p=A_VALUE_WEIGHTS))
                domain_type = str(self.rng.choice(PRIVATE_DOMAIN_TYPES))
            # About 10% of stores have a missing brand name.
            if self.rng.random() < 0.1:
                brand = None
            else:
                brand = BRAND_NAMES[int(self.rng.integers(len(BRAND_NAMES)))]
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": ORG_PATHS[int(self.rng.integers(len(ORG_PATHS)))],
                    "private_domain_type": domain_type,
                    "a_value_type": a_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_warehouses(self):
        return pd.DataFrame(BUSINESS_GROUPS, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        biz_ids = warehouse_df["biz_id"].tolist()
        keys = store_df["store_key"].tolist()
        openings = store_df["opening_date"].tolist()

        rows = []
        for k in range(num_sales):
            idx = k % len(keys)
            opening = openings[idx]
            span = max((today - opening).days, 0)
            # Offset starts 30 days before opening to create outlier records.
            offset = int(self.rng.integers(-30, span + 1))
            trans_date = pd.Timestamp(opening) + pd.Timedelta(days=offset)
            amount = round(float(self.rng.uniform(100.0, 3000.0)), 2)

            r = self.rng.random()
            if r < 0.04:
                amount = None  # missing amount
            elif r < 0.08:
                amount = 0.0 if self.rng.random() < 0.5 else -amount  # invalid amount

            biz = biz_ids[int(self.rng.integers(len(biz_ids)))]
            row = {
                "store_key": keys[idx],
                "biz_id": biz,
                "trans_date": trans_date,
                "amount": amount,
            }
            rows.append(row)
            # About 5% of records are duplicated to exercise deduplication.
            if self.rng.random() < 0.05:
                rows.append(dict(row))

        sales_df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df
