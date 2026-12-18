"""Simulated multi-source data generator for store, sales and warehouse tables."""

import random
from datetime import datetime

import pandas as pd

import config

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as DataFrames."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df).

        store_df has exactly num_stores rows and sales_df has exactly num_sales rows
        (sales_df is empty when there are no stores).
        """
        num_stores = max(0, int(num_stores))
        num_sales = max(0, int(num_sales))
        today = pd.Timestamp(datetime.now().date())

        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rng = self._rng
        all_types = config.RELEVANT_PRIVATE_DOMAIN_TYPES + config.OTHER_PRIVATE_DOMAIN_TYPES
        rows = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one qualifying high-value store.
                a_value = config.HIGH_VALUE_TYPE
                private_type = config.RELEVANT_PRIVATE_DOMAIN_TYPES[0]
            else:
                if rng.random() < 0.7:
                    a_value = config.HIGH_VALUE_TYPE
                else:
                    a_value = rng.choice(config.NON_HIGH_VALUE_TYPES)
                private_type = rng.choice(all_types)

            brand = rng.choice(config.BRAND_NAMES)
            roll = rng.random()
            if roll < 0.05:
                brand = None  # missing brand
            elif roll < 0.08:
                brand = ""  # empty brand

            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": rng.choice(config.ORG_PATHS),
                    "private_domain_type": private_type,
                    "a_value_type": a_value,
                    "opening_date": today - pd.Timedelta(days=rng.randint(800, 1500)),
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self):
        rows = [{"biz_id": k, "git_repo": v} for k, v in config.WAREHOUSES.items()]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, num_sales, today):
        rng = self._rng
        biz_ids = list(config.WAREHOUSES.keys())
        store_records = store_df.to_dict("records")
        rows = []

        if store_records:
            for _ in range(num_sales):
                store = rng.choice(store_records)
                opening = pd.Timestamp(store["opening_date"])
                window_start = max(opening, today - pd.Timedelta(days=730))
                span = max(0, (today - window_start).days)
                trans_date = window_start + pd.Timedelta(days=rng.randint(0, span))
                amount = round(rng.uniform(50, 5000), 2)

                roll = rng.random()
                if roll < 0.03:
                    amount = None  # NULL amount
                elif roll < 0.06:
                    amount = -abs(amount) if rng.random() < 0.5 else 0.0  # abnormal amount
                elif roll < 0.09:
                    trans_date = opening - pd.Timedelta(days=rng.randint(1, 60))  # before opening

                rows.append(
                    {
                        "trans_date": trans_date,
                        "store_key": store["store_key"],
                        "store_id": store["store_id"],
                        "amount": amount,
                        "biz_id": rng.choice(biz_ids),
                    }
                )

        # Inject duplicate records (same composite key) by overwriting existing
        # rows, so the total number of sales rows stays exactly num_sales.
        n = len(rows)
        if n > 1:
            for _ in range(int(n * 0.05)):
                src = rng.randrange(n)
                dst = rng.randrange(n)
                if src == dst:
                    continue
                copy = dict(rows[src])
                copy["amount"] = round(rng.uniform(50, 5000), 2)
                rows[dst] = copy

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = df["amount"].astype(float)
        return df.reset_index(drop=True)
