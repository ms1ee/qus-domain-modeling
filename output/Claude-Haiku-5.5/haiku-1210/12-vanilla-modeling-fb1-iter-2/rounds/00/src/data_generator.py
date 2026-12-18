"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames: the store dimension table, the sales detail
table and the warehouse information table. The generator is deterministic for a
given seed and deliberately includes some dirty records (missing amounts,
non-positive amounts, transactions before the opening date, duplicates, and
missing brand names) so that the cleansing logic has something to clean.
"""

import random
from datetime import datetime, timedelta

import pandas as pd

HIGH_VALUE = "High Value"
NON_HIGH_VALUE_TYPES = ["Standard", "Mass"]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
BRAND_NAMES = [
    "Luxe Atelier",
    "Maison Verde",
    "Aurora Jewelry",
    "Noble Timepiece",
    "Velour Cosmetics",
]
ORG_PATHS = [
    "Group/East/Shanghai",
    "Group/North/Beijing",
    "Group/South/Shenzhen",
    "Group/West/Chengdu",
]
WAREHOUSES = [
    ("BG001", "wh-east-01"),
    ("BG002", "wh-north-02"),
    ("BG003", "wh-south-03"),
    ("BG004", "wh-west-04"),
]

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

MAX_HISTORY_DAYS = 365
MIN_OPENING_AGE_DAYS = 400
MAX_OPENING_AGE_DAYS = 1000
MIN_AMOUNT = 50.0
MAX_AMOUNT = 5000.0
BRAND_MISSING_RATE = 0.10
DIRTY_NULL_RATE = 0.03
DIRTY_NEGATIVE_RATE = 0.03
DIRTY_EARLY_DATE_RATE = 0.02


class DataGenerator:
    """Creates simulated store, sales and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed
        self._rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        now = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        store_records = self._build_stores(num_stores, now)
        sales_records = self._build_sales(store_records, num_sales, now)

        store_df = pd.DataFrame(store_records, columns=STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])

        sales_df = pd.DataFrame(sales_records, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")

        warehouse_df = pd.DataFrame(WAREHOUSES, columns=WAREHOUSE_COLUMNS)
        return store_df, sales_df, warehouse_df

    def _build_stores(self, num_stores, now):
        records = []
        for i in range(num_stores):
            if i % 4 != 3:
                a_value_type = HIGH_VALUE
            else:
                a_value_type = self._rng.choice(NON_HIGH_VALUE_TYPES)
            brand_name = None if self._rng.random() < BRAND_MISSING_RATE else self._rng.choice(BRAND_NAMES)
            opening_date = now - timedelta(
                days=self._rng.randint(MIN_OPENING_AGE_DAYS, MAX_OPENING_AGE_DAYS)
            )
            records.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand_name,
                    "org_path": self._rng.choice(ORG_PATHS),
                    "private_domain_type": PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)],
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
                }
            )
        return records

    def _build_sales(self, stores, num_sales, now):
        num_stores = len(stores)
        history_start = now - timedelta(days=MAX_HISTORY_DAYS)
        records = []
        for idx in range(num_sales):
            if idx < num_stores:
                store = stores[idx]
            else:
                store = stores[self._rng.randrange(num_stores)]

            opening = store["opening_date"]
            start = max(opening, history_start)
            span_days = max((now - start).days, 0)
            trans_date = start + timedelta(days=self._rng.randint(0, span_days))
            amount = round(self._rng.uniform(MIN_AMOUNT, MAX_AMOUNT), 2)
            biz_id, _ = self._rng.choice(WAREHOUSES)

            # Dirty rows are only injected after the first row of every store,
            # so that every store keeps at least one clean transaction.
            if idx >= num_stores:
                roll = self._rng.random()
                if roll < DIRTY_NULL_RATE:
                    amount = None
                elif roll < DIRTY_NULL_RATE + DIRTY_NEGATIVE_RATE:
                    amount = -abs(amount)
                elif roll < DIRTY_NULL_RATE + DIRTY_NEGATIVE_RATE + DIRTY_EARLY_DATE_RATE:
                    trans_date = opening - timedelta(days=self._rng.randint(1, 60))

            records.append(
                {
                    "trans_date": trans_date,
                    "store_key": store["store_key"],
                    "biz_id": biz_id,
                    "amount": amount,
                }
            )

        # Inject a few duplicated rows (same biz_id + trans_date + store) to
        # exercise the composite-key deduplication.
        if num_sales > num_stores + 1:
            dup_count = max(1, num_sales // 25)
            for _ in range(dup_count):
                tgt = self._rng.randrange(num_stores + 1, num_sales)
                src = self._rng.randrange(num_stores, tgt)
                records[tgt] = dict(records[src])
        return records
