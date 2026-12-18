"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames that mimic the source systems described in the PRD:
the store dimension table, the sales detail table and the warehouse information table.
Dirty records (missing amounts, non-positive amounts, pre-opening transactions and
duplicates) are injected on purpose so that the cleansing logic can be exercised.
"""

import random
from datetime import date, datetime, timedelta

import pandas as pd


STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]

SALES_COLUMNS = [
    "trans_date",
    "store_key",
    "store_id",
    "amount",
    "biz_id",
]

WAREHOUSE_COLUMNS = [
    "biz_id",
    "git_repo",
]

PRIVATE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise Partner",
    "Online Agent",
]

A_VALUE_TYPES = ["High Value", "Standard Value", "Low Value"]

BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Maison Verde",
    "Crest Watches",
    "Velvet Leather",
]

REGIONS = ["East China", "North China", "South China", "West China"]
CITIES = ["Shanghai", "Beijing", "Shenzhen", "Chengdu", "Hangzhou"]

WAREHOUSES = [
    ("BIZ001", "repo-east-01"),
    ("BIZ002", "repo-north-02"),
    ("BIZ003", "repo-south-03"),
    ("BIZ004", "repo-west-04"),
    ("BIZ005", "repo-central-05"),
]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    OPENING_START = date(2019, 1, 1)
    OPENING_END = date(2023, 6, 30)

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames.

        The first store is always a 'High Value' store with a 'Headquarters Direct'
        private domain type, and the first sales record is always clean, so the
        processing pipeline always has data to work with when num_stores >= 1 and
        num_sales >= 1.
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, num_stores):
        span_days = (self.OPENING_END - self.OPENING_START).days
        rows = []
        for i in range(num_stores):
            store_id = f"ST{i + 1:05d}"
            store_key = f"SK{i + 1:05d}"
            if i == 0:
                a_value_type = "High Value"
                private_domain_type = "Headquarters Direct"
                brand_name = BRAND_NAMES[0]
            else:
                a_value_type = self._rng.choices(
                    A_VALUE_TYPES, weights=[0.4, 0.4, 0.2]
                )[0]
                private_domain_type = self._rng.choice(PRIVATE_DOMAIN_TYPES)
                brand_name = (
                    None if self._rng.random() < 0.1 else self._rng.choice(BRAND_NAMES)
                )
            region = self._rng.choice(REGIONS)
            city = self._rng.choice(CITIES)
            org_path = f"{region}/{city}/{store_id}"
            opening_date = self.OPENING_START + timedelta(
                days=self._rng.randint(0, span_days)
            )
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand_name,
                    "org_path": org_path,
                    "private_domain_type": private_domain_type,
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    # --------------------------------------------------------------- warehouses
    def _generate_warehouses(self):
        return pd.DataFrame(WAREHOUSES, columns=WAREHOUSE_COLUMNS)

    # -------------------------------------------------------------------- sales
    def _generate_sales(self, store_df, num_sales):
        today = datetime.now().date()
        stores = store_df.to_dict("records")
        rows = []
        for i in range(num_sales):
            if i < len(stores):
                idx = i
            else:
                idx = self._rng.randrange(len(stores))
            store = stores[idx]
            opening = pd.Timestamp(store["opening_date"]).date()
            latest = max(today, opening + timedelta(days=30))
            span_days = (latest - opening).days
            trans_date = opening + timedelta(days=self._rng.randint(0, span_days))
            amount = round(self._rng.uniform(500.0, 8000.0), 2)
            biz_id = self._rng.choice(WAREHOUSES)[0]

            if i > 0:
                roll = self._rng.random()
                if roll < 0.03:
                    # Missing amount
                    amount = None
                elif roll < 0.06:
                    # Non-positive amount
                    amount = round(-self._rng.uniform(0.0, 200.0), 2)
                elif roll < 0.09:
                    # Transaction before store opening
                    trans_date = opening - timedelta(days=self._rng.randint(1, 365))

            row = {
                "trans_date": trans_date,
                "store_key": store["store_key"],
                "store_id": store["store_id"],
                "amount": amount,
                "biz_id": biz_id,
            }
            rows.append(row)

            # Occasionally duplicate a record to exercise deduplication.
            if i > 0 and self._rng.random() < 0.05:
                rows.append(dict(row))

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
