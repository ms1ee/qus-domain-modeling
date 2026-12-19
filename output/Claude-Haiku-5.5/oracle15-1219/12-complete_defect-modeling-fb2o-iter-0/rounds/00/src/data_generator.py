"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames that mimic the source systems described in the PRD:
store dimension table, sales detail table and warehouse information table.
Some dirty records (NULL amounts, non-positive amounts, transactions before the
opening date, brand names missing, duplicated composite keys) are injected on purpose
so that the cleansing logic of the data processor has something to work on.
"""

from __future__ import annotations

import random
from datetime import datetime
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd

HIGH_VALUE = "High Value"
NORMAL_VALUE = "Normal Value"

BRAND_NAMES = [
    "Lumiere",
    "Aurora Atelier",
    "Velvet Oak",
    "Nova Jewels",
    "Crestline",
    "Maison Rose",
    "Ember and Co",
]
ORG_REGIONS = ["East", "South", "North", "West", "Central"]
CITIES = ["Shanghai", "Shenzhen", "Beijing", "Chengdu", "Hangzhou", "Wuhan"]
PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat", "App Membership"]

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

    def __init__(self, seed: Optional[int] = 42) -> None:
        self._seed = seed
        self._rng = np.random.default_rng(seed)
        self._py_rng = random.Random(seed)

    def generate_all_data(
        self, num_stores: int, num_sales: int
    ) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses(max(3, num_stores // 3))
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, num_stores: int, today: pd.Timestamp) -> pd.DataFrame:
        earliest = pd.Timestamp("2018-01-01")
        latest_opening = today - pd.Timedelta(days=365)
        span = max((latest_opening - earliest).days, 1)

        rows: List[dict] = []
        for i in range(num_stores):
            opening = earliest + pd.Timedelta(days=int(self._rng.integers(0, span)))
            brand = None if self._py_rng.random() < 0.10 else self._py_rng.choice(BRAND_NAMES)
            region = self._py_rng.choice(ORG_REGIONS)
            city = self._py_rng.choice(CITIES)
            a_value = HIGH_VALUE if (i == 0 or self._py_rng.random() < 0.6) else NORMAL_VALUE
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": f"HQ/{region}/{city}/Store-{i + 1:05d}",
                    "private_domain_type": self._py_rng.choice(PRIVATE_DOMAIN_TYPES),
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    # -------------------------------------------------------------- warehouses
    def _generate_warehouses(self, count: int) -> pd.DataFrame:
        rows = [
            {"biz_id": f"BIZ{i + 1:03d}", "git_repo": f"WH-{i + 1:03d}"}
            for i in range(count)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    # ------------------------------------------------------------------- sales
    def _generate_sales(
        self,
        store_df: pd.DataFrame,
        warehouse_df: pd.DataFrame,
        num_sales: int,
        today: pd.Timestamp,
    ) -> pd.DataFrame:
        biz_ids = warehouse_df["biz_id"].tolist()
        store_records = store_df.to_dict("records")
        rows: List[dict] = []

        for _ in range(num_sales):
            store = store_records[int(self._rng.integers(0, len(store_records)))]
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 1)
            trans = opening + pd.Timedelta(days=int(self._rng.integers(0, span)))
            amount = round(float(self._rng.uniform(20.0, 3000.0)), 2)
            biz = biz_ids[int(self._rng.integers(0, len(biz_ids)))]

            roll = self._py_rng.random()
            if roll < 0.03:
                # NULL amount
                amount = np.nan
            elif roll < 0.06:
                # non-positive amount
                amount = round(-self._py_rng.uniform(0.0, 100.0), 2)
            elif roll < 0.09:
                # transaction earlier than store opening date
                trans = opening - pd.Timedelta(days=self._py_rng.randint(1, 30))

            rows.append(
                {
                    "trans_date": trans,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": biz,
                }
            )

        # duplicated composite keys (biz_id + trans_date + store_id) with different amounts
        if rows:
            dup_count = max(1, num_sales // 30)
            for _ in range(dup_count):
                src = dict(rows[self._py_rng.randrange(len(rows))])
                if pd.notna(src["amount"]):
                    src["amount"] = round(float(src["amount"]) * 1.05, 2)
                rows.append(src)

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
