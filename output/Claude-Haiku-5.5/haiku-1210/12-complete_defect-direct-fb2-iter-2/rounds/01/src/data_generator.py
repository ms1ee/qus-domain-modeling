"""Simulated multi-source data generator.

Produces three pandas DataFrames that mimic the source tables described in the PRD:
store dimension table, sales detail table and warehouse information table.
"""

from __future__ import annotations

import random
from datetime import datetime
from typing import Optional, Tuple

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Atelier",
    "Aurora Jewelry",
    "Velvet Timepieces",
    "Maison Noir",
    "Crystal Lane",
    "Oro & Co",
]

PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Community Group",
    "Membership App",
    "Official Account",
]

REGIONS = {
    "East China": ["Shanghai", "Hangzhou", "Nanjing"],
    "South China": ["Shenzhen", "Guangzhou"],
    "North China": ["Beijing", "Tianjin"],
    "West China": ["Chengdu", "Xi'an"],
}

MALLS = ["Central Plaza", "Riverside Mall", "Grand Galleria", "Skyline Center"]

OTHER_VALUE_TYPES = ["General Value", "Normal"]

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
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed: Optional[int] = None, num_business_groups: int = 5) -> None:
        if num_business_groups <= 0:
            raise ValueError("num_business_groups must be positive")
        self.seed = seed
        self.num_business_groups = num_business_groups
        self._rng = random.Random(seed)

    def generate_all_data(
        self, num_stores: int = 10, num_sales: int = 100
    ) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Return (store_df, sales_df, warehouse_df).

        The sales table intentionally contains a small share of dirty records
        (negative amounts, NULL amounts, dates before store opening, duplicates)
        so that the cleansing stage has real work to do.
        """
        if num_stores <= 0:
            raise ValueError("num_stores must be positive")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        now = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, now)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, now)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Store dimension table
    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores: int, now: pd.Timestamp) -> pd.DataFrame:
        rows = []
        region_items = list(REGIONS.items())
        for i in range(num_stores):
            region, cities = region_items[i % len(region_items)]
            city = self._rng.choice(cities)
            mall = self._rng.choice(MALLS)
            brand = BRANDS[i % len(BRANDS)]
            if i % 7 == 6:
                brand = None  # simulate missing brand names
            if i % 3 == 0:
                value_type = "High Value"
            else:
                value_type = self._rng.choice(OTHER_VALUE_TYPES)
            opening = now - pd.Timedelta(days=self._rng.randint(180, 540))
            rows.append(
                {
                    "store_key": 1001 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": f"{region}/{city}/{mall}",
                    "private_domain_type": PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)],
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Warehouse information table
    # ------------------------------------------------------------------ #
    def _generate_warehouses(self) -> pd.DataFrame:
        rows = [
            {"biz_id": f"BG{i + 1:02d}", "git_repo": f"WH-{i + 1:03d}"}
            for i in range(self.num_business_groups)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    # ------------------------------------------------------------------ #
    # Sales detail table
    # ------------------------------------------------------------------ #
    def _generate_sales(
        self,
        store_df: pd.DataFrame,
        warehouse_df: pd.DataFrame,
        num_sales: int,
        now: pd.Timestamp,
    ) -> pd.DataFrame:
        rows = []
        stores = store_df.to_dict("records")
        biz_ids = warehouse_df["biz_id"].tolist()

        for k in range(num_sales):
            st = stores[k % len(stores)]  # round-robin keeps every store populated
            biz = biz_ids[(k // len(stores)) % len(biz_ids)]
            open_dt = pd.Timestamp(st["opening_date"])
            span = max((now - open_dt).days, 1)

            if k % 29 == 13:
                # outlier: transaction earlier than the store opening date
                ts = open_dt - pd.Timedelta(days=self._rng.randint(1, 30))
            else:
                ts = open_dt + pd.Timedelta(days=self._rng.randint(0, span - 1))

            amount = round(self._rng.uniform(50.0, 5000.0), 2)
            if k % 17 == 5:
                amount = -amount  # outlier: non-positive amount
            if k % 23 == 11:
                amount = np.nan  # missing amount

            row = {
                "trans_date": ts,
                "store_key": st["store_key"],
                "store_id": st["store_id"],
                "amount": amount,
                "biz_id": biz,
            }
            rows.append(row)
            if k % 31 == 7:
                rows.append(dict(row))  # duplicate record for deduplication

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce").astype(float)
        return df.reset_index(drop=True)
