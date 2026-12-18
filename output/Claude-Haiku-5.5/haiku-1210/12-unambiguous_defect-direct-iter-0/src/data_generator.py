"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store_df     : store dimension table
  * sales_df     : sales detail table
  * warehouse_df : warehouse information table
"""

import random
from typing import Tuple

import numpy as np
import pandas as pd

BRANDS = ["Luxora", "Aurelle", "Velvet Oak", "Maison Nove", "Crestline", "Sable & Co"]
REGIONS = ["North", "South", "East", "West"]
CITIES = ["Shanghai", "Beijing", "Shenzhen", "Hangzhou", "Chengdu"]
DOMAIN_TYPES = ["Membership", "Mini Program", "Community", "Official Account"]
VALUE_TYPES = ["High Value", "Medium Value", "Low Value"]
VALUE_TYPE_WEIGHTS = [0.4, 0.35, 0.25]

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
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)
        self.py_rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses(num_stores)
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _generate_stores(self, n: int) -> pd.DataFrame:
        today = pd.Timestamp.now().normalize()
        rows = []
        for i in range(n):
            store_key = i + 1
            brand = self.py_rng.choice(BRANDS)
            if self.py_rng.random() < 0.1:
                brand = None  # missing brand, to be filled during cleansing
            region = self.py_rng.choice(REGIONS)
            city = self.py_rng.choice(CITIES)
            org_path = f"HQ/{region}/{city}"
            domain = self.py_rng.choice(DOMAIN_TYPES)
            value_type = self.py_rng.choices(VALUE_TYPES, weights=VALUE_TYPE_WEIGHTS)[0]

            # Guarantee at least a couple of relevant high-value stores.
            if i == 0:
                value_type = "High Value"
                domain = "Membership"
            elif i == 1:
                value_type = "High Value"
                domain = "Mini Program"

            opening = today - pd.Timedelta(days=self.py_rng.randint(400, 365 * 6))
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": f"S{store_key:05d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_warehouses(self, num_stores: int) -> pd.DataFrame:
        count = max(2, num_stores // 3)
        rows = [
            {"biz_id": f"BIZ{i:03d}", "git_repo": f"wh-repo-{i:02d}"}
            for i in range(1, count + 1)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, m: int, store_df: pd.DataFrame, wh_df: pd.DataFrame) -> pd.DataFrame:
        if m == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        stores = store_df.to_dict("records")
        n = len(stores)
        biz_ids = wh_df["biz_id"].tolist()
        today = pd.Timestamp.now().normalize()
        rows = []

        for i in range(m):
            if i < n:
                # Every store receives at least one clean sale record.
                store = stores[i]
                anomaly = False
            else:
                store = stores[self.py_rng.randrange(n)]
                anomaly = True

            opening = pd.Timestamp(store["opening_date"])
            span = max(1, (today - opening).days - 1)
            trans = opening + pd.Timedelta(days=self.py_rng.randrange(span))
            amount = round(self.py_rng.uniform(100.0, 5000.0), 2)

            if anomaly:
                r = self.py_rng.random()
                if r < 0.05:
                    # outlier: zero or negative amount
                    amount = self.py_rng.choice([0.0, -round(self.py_rng.uniform(1.0, 500.0), 2)])
                elif r < 0.10:
                    # missing amount
                    amount = np.nan
                elif r < 0.15:
                    # transaction before store opening date
                    trans = opening - pd.Timedelta(days=self.py_rng.randint(1, 30))

            row = {
                "trans_date": trans,
                "store_key": store["store_key"],
                "amount": amount,
                "biz_id": self.py_rng.choice(biz_ids),
            }
            rows.append(row)

            # occasional duplicate record for deduplication testing
            if anomaly and self.py_rng.random() < 0.05:
                rows.append(dict(row))

        return pd.DataFrame(rows, columns=SALES_COLUMNS)
