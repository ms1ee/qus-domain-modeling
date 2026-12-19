"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames that mimic the source systems described in the PRD:
store dimension table, sales detail table and warehouse information table.
The generated data intentionally contains a few dirty records (missing brand names,
NULL amounts, non-positive amounts, transactions before opening, duplicates) so that
the cleansing logic of the DataProcessor can be exercised.
"""

import random
from datetime import datetime

import pandas as pd


class DataGenerator:
    BRANDS = ["Luxe Avenue", "Aurum House", "Velvet Co", "Crest Atelier", "Noble Gate"]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Nanjing",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
    OPENING_START = pd.Timestamp("2019-01-01")
    OPENING_SPAN_DAYS = 1460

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
        self.seed = seed
        self.rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores):
        rows = []
        for i in range(num_stores):
            if i == 0:
                a_value = "High Value"
                domain = "Headquarters Direct"
            elif i % 4 == 3:
                a_value = "Normal Value"
                domain = self.rng.choice(self.DOMAIN_TYPES)
            else:
                a_value = "High Value"
                domain = self.rng.choice(self.DOMAIN_TYPES)

            # Every 7th store has a missing brand name (dirty data).
            brand = None if i % 7 == 6 else self.rng.choice(self.BRANDS)
            opening = self.OPENING_START + pd.Timedelta(
                days=self.rng.randint(0, self.OPENING_SPAN_DAYS)
            )
            rows.append(
                {
                    "store_key": f"SK{i + 1:04d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self.rng.choice(self.ORG_PATHS),
                    "private_domain_type": domain,
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": list(self.BIZ_IDS),
                "git_repo": [f"wh-{i + 1:03d}" for i in range(len(self.BIZ_IDS))],
            },
            columns=self.WAREHOUSE_COLUMNS,
        )

    def _generate_sales(self, store_df, num_sales):
        today = pd.Timestamp(datetime.now().date())
        keys = store_df["store_key"].tolist()
        openings = dict(zip(store_df["store_key"], store_df["opening_date"]))
        rows = []
        for j in range(num_sales):
            # First transactions cycle through every store so that all stores have sales.
            idx = j if j < len(keys) else self.rng.randrange(len(keys))
            key = keys[idx]
            opening = openings[key]
            span = max(1, (today - opening).days)
            trans = opening + pd.Timedelta(days=self.rng.randint(0, span))
            amount = round(self.rng.uniform(50, 5000), 2)

            if j % 23 == 7:
                amount = None  # NULL amount
            elif j % 29 == 11:
                amount = -abs(amount)  # non-positive amount
            elif j % 31 == 13:
                trans = opening - pd.Timedelta(days=self.rng.randint(5, 60))  # before opening

            rows.append(
                {
                    "trans_date": trans,
                    "store_key": key,
                    "amount": amount,
                    "biz_id": self.rng.choice(self.BIZ_IDS),
                }
            )

        # Inject exact duplicates (same biz_id, trans_date, store) to exercise deduplication.
        rows.extend([dict(r) for r in rows[:3]])

        df = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
