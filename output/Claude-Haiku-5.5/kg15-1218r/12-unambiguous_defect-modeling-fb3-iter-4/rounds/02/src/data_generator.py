"""Simulated multi-source data generation for high-value retail store analytics."""
import random
from datetime import datetime

import pandas as pd

RELEVANT_PRIVATE_DOMAIN_TYPES = ["Enterprise WeChat", "Mini Program", "Official Account"]
OTHER_PRIVATE_DOMAIN_TYPES = ["Offline Only"]
BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
BRAND_NAMES = ["Brand-A", "Brand-B", "Brand-C", "Brand-D", "Brand-E"]

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=42):
        self.seed = seed
        self._rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        today = pd.Timestamp(datetime.now().date())

        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, num_sales, today)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            opening = today - pd.Timedelta(days=self._rng.randint(400, 1500))
            is_high = (i == 0) or (i % 2 == 0)
            if i == 0:
                private = RELEVANT_PRIVATE_DOMAIN_TYPES[0]
            elif i % 4 == 3:
                private = OTHER_PRIVATE_DOMAIN_TYPES[0]
            else:
                private = RELEVANT_PRIVATE_DOMAIN_TYPES[i % len(RELEVANT_PRIVATE_DOMAIN_TYPES)]
            brand = None if i % 7 == 3 else BRAND_NAMES[i % len(BRAND_NAMES)]
            if is_high:
                value_type = "High Value"
            else:
                value_type = self._rng.choice(["Mid Value", "Low Value"])
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": f"HQ/Region-{i % 3 + 1}/City-{i % 5 + 1}",
                    "private_domain_type": private,
                    "opening_date": opening,
                    "a_value_type": value_type,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_sales(self, store_df, num_sales, today):
        rows = []
        stores = store_df.to_dict("records")
        n = len(stores)
        if n == 0 or num_sales == 0:
            return pd.DataFrame(rows, columns=SALES_COLUMNS)

        for i in range(num_sales):
            store = stores[i % n]
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 0)
            biz = BIZ_IDS[i % len(BIZ_IDS)]
            trans_date = opening + pd.Timedelta(days=self._rng.randint(0, span))
            amount = round(self._rng.uniform(500, 8000), 2)

            if i % 13 == 5:
                amount = None  # missing amount
            elif i % 17 == 9:
                amount = -round(self._rng.uniform(10, 500), 2)  # abnormal amount
            elif i % 19 == 11:
                trans_date = opening - pd.Timedelta(days=self._rng.randint(1, 30))  # before opening

            row = {
                "trans_date": trans_date,
                "store_key": store["store_key"],
                "amount": amount,
                "biz_id": biz,
            }
            rows.append(row)
            if i % 23 == 6:
                rows.append(dict(row))  # duplicate record
        return pd.DataFrame(rows, columns=SALES_COLUMNS)

    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": BIZ_IDS,
                "git_repo": [f"WH-{k + 1:02d}" for k in range(len(BIZ_IDS))],
            },
            columns=WAREHOUSE_COLUMNS,
        )
