"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames:
  * store dimension table
  * sales detail table
  * warehouse information table
The generated data intentionally contains a few dirty records (missing brand names,
NULL amounts, non-positive amounts, transactions before the opening date and
duplicated transactions) so that the cleansing logic of the pipeline is exercised.
Each high-value store with a relevant private domain type is guaranteed at least one
clean sales record (when enough sales are requested) so the joined result is non-empty.
"""

import random
from datetime import date, datetime

import numpy as np
import pandas as pd

PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat", "Community Group"]
RELEVANT_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat"]
A_VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
BRAND_NAMES = [
    "Aurora Jewelry",
    "Lumina Watches",
    "Velvet Atelier",
    "Crown Leather",
    "Noble Cosmetics",
]
ORG_PATHS = [
    "East Region/Shanghai/Flagship Mall",
    "North Region/Beijing/Central Plaza",
    "South Region/Shenzhen/Harbor Center",
    "West Region/Chengdu/Riverside Mall",
]
NUM_BUSINESS_GROUPS = 5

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


def _to_today(value=None) -> pd.Timestamp:
    """Normalize a date-like value (None, date, datetime, Timestamp or string) to a midnight Timestamp."""
    if value is None:
        return pd.Timestamp(datetime.now().date())
    if isinstance(value, pd.Timestamp):
        return value.normalize()
    if isinstance(value, datetime):
        return pd.Timestamp(value.date())
    if isinstance(value, date):
        return pd.Timestamp(value)
    return pd.Timestamp(pd.to_datetime(value)).normalize()


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed: int = 42):
        self._rng = np.random.default_rng(seed)
        self._py_rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = _to_today()
        warehouse_df = self._generate_warehouses()
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Warehouse
    # ------------------------------------------------------------------ #
    def _generate_warehouses(self) -> pd.DataFrame:
        biz_ids = [f"BIZ{i:03d}" for i in range(1, NUM_BUSINESS_GROUPS + 1)]
        git_repos = [f"wh-{biz.lower()}-repo" for biz in biz_ids]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": git_repos}, columns=WAREHOUSE_COLUMNS)

    # ------------------------------------------------------------------ #
    # Stores
    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores: int, today=None) -> pd.DataFrame:
        today = _to_today(today)
        num_stores = int(num_stores)
        records = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one relevant high-value store.
                a_value = "High Value"
                domain = "Mini Program"
            else:
                if self._py_rng.random() < 0.6:
                    a_value = "High Value"
                else:
                    a_value = self._py_rng.choice(A_VALUE_TYPES[1:])
                if self._py_rng.random() < 0.85:
                    domain = self._py_rng.choice(RELEVANT_DOMAIN_TYPES)
                else:
                    domain = "Community Group"

            brand = None if self._py_rng.random() < 0.1 else self._py_rng.choice(BRAND_NAMES)
            opening_offset = int(self._rng.integers(500, 1001))
            records.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self._py_rng.choice(ORG_PATHS),
                    "private_domain_type": domain,
                    "a_value_type": a_value,
                    "opening_date": today - pd.Timedelta(days=opening_offset),
                }
            )

        store_df = pd.DataFrame(records, columns=STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    # ------------------------------------------------------------------ #
    # Sales
    # ------------------------------------------------------------------ #
    def _random_trans_date(self, opening, today):
        opening = pd.Timestamp(opening)
        span_days = max((today - opening).days, 1)
        offset = int(self._rng.integers(0, span_days + 1))
        return opening + pd.Timedelta(days=offset)

    def _generate_sales(
        self,
        store_df: pd.DataFrame,
        warehouse_df: pd.DataFrame,
        num_sales: int,
        today=None,
    ) -> pd.DataFrame:
        today = _to_today(today)
        num_sales = int(num_sales)
        biz_ids = warehouse_df["biz_id"].tolist()
        store_records = store_df.to_dict("records")
        relevant_stores = [
            s
            for s in store_records
            if s["a_value_type"] == "High Value" and s["private_domain_type"] in RELEVANT_DOMAIN_TYPES
        ]
        rows = []

        # First, give every relevant high-value store one clean transaction (as far as the budget allows).
        for store in relevant_stores:
            if len(rows) >= num_sales:
                break
            opening = pd.Timestamp(store["opening_date"])
            amount = round(float(self._rng.uniform(50.0, 3000.0)), 2)
            rows.append(
                {
                    "trans_date": self._random_trans_date(opening, today),
                    "store_key": store["store_key"],
                    "store_id": store["store_id"],
                    "amount": amount,
                    "biz_id": self._py_rng.choice(biz_ids),
                }
            )

        while len(rows) < num_sales and store_records:
            store = store_records[self._py_rng.randrange(len(store_records))]
            opening = pd.Timestamp(store["opening_date"])
            trans_date = self._random_trans_date(opening, today)
            amount = round(float(self._rng.uniform(50.0, 3000.0)), 2)

            roll = self._py_rng.random()
            if roll < 0.05:
                amount = None  # NULL amount
            elif roll < 0.07:
                amount = -amount  # abnormal non-positive amount
            elif roll < 0.09:
                # transaction earlier than store opening date
                trans_date = opening - pd.Timedelta(days=self._py_rng.randint(1, 30))

            row = {
                "trans_date": trans_date,
                "store_key": store["store_key"],
                "store_id": store["store_id"],
                "amount": amount,
                "biz_id": self._py_rng.choice(biz_ids),
            }
            rows.append(row)

            # Occasionally duplicate a transaction record.
            if self._py_rng.random() < 0.03:
                rows.append(dict(row))

        sales_df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df
