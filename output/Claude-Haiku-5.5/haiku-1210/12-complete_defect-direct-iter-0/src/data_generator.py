"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames that mimic the source systems described in the PRD:
- store dimension table
- sales detail table (with a small share of dirty records for cleansing)
- warehouse information table
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = [
    "Luxora",
    "Aurelle",
    "Maison Verde",
    "Noble Pearl",
    "Crest & Co",
    "Velvet Oak",
    "Solstice",
]

ORG_REGIONS = {
    "East": ["Shanghai", "Hangzhou", "Nanjing"],
    "South": ["Shenzhen", "Guangzhou", "Xiamen"],
    "North": ["Beijing", "Tianjin", "Jinan"],
    "West": ["Chengdu", "Xian", "Chongqing"],
}

PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Enterprise WeChat",
    "App Membership",
    "Official Account",
]

OTHER_VALUE_TYPES = ["Normal Value", "Low Value"]
BUSINESS_GROUPS = ["BG001", "BG002", "BG003", "BG004", "BG005"]

MISSING_BRAND_RATE = 0.10
DIRTY_RATE = 0.03          # probability of each dirty type per sales row
DUPLICATE_RATE = 0.03      # share of sales rows duplicated
HIGH_VALUE_SALES_SHARE = 0.70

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

    def __init__(self, seed: int | None = None):
        self.rng = np.random.default_rng(seed)
        self.today = pd.Timestamp(datetime.now().date())

    def generate_all_data(self, num_stores: int, num_sales: int):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Store dimension
    # ------------------------------------------------------------------
    def _generate_stores(self, num_stores: int) -> pd.DataFrame:
        records = []
        for i in range(num_stores):
            store_key = i + 1
            store_id = f"ST{store_key:05d}"
            if self.rng.random() < MISSING_BRAND_RATE:
                brand = None
            else:
                brand = str(self.rng.choice(BRANDS))
            region = str(self.rng.choice(list(ORG_REGIONS.keys())))
            city = str(self.rng.choice(ORG_REGIONS[region]))
            # Even-indexed stores are High Value, so at least half of the stores qualify.
            if i % 2 == 0:
                value_type = "High Value"
            else:
                value_type = str(self.rng.choice(OTHER_VALUE_TYPES))
            opening_offset = int(self.rng.integers(365, 365 * 4))
            records.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": f"HQ/{region}/{city}/{store_id}",
                    "private_domain_type": str(self.rng.choice(PRIVATE_DOMAIN_TYPES)),
                    "a_value_type": value_type,
                    "opening_date": self.today - pd.Timedelta(days=opening_offset),
                }
            )
        return pd.DataFrame(records, columns=STORE_COLUMNS)

    # ------------------------------------------------------------------
    # Warehouse information
    # ------------------------------------------------------------------
    def _generate_warehouses(self) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "biz_id": BUSINESS_GROUPS,
                "git_repo": [f"warehouse-repo-{bg.lower()}" for bg in BUSINESS_GROUPS],
            },
            columns=WAREHOUSE_COLUMNS,
        )

    # ------------------------------------------------------------------
    # Sales details
    # ------------------------------------------------------------------
    def _generate_sales(
        self,
        store_df: pd.DataFrame,
        warehouse_df: pd.DataFrame,
        num_sales: int,
    ) -> pd.DataFrame:
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        biz_ids = warehouse_df["biz_id"].tolist()
        high_pos = np.flatnonzero(store_df["a_value_type"].to_numpy() == "High Value")
        all_pos = np.arange(len(store_df))

        records = []
        for _ in range(num_sales):
            if len(high_pos) > 0 and self.rng.random() < HIGH_VALUE_SALES_SHARE:
                pos = int(self.rng.choice(high_pos))
            else:
                pos = int(self.rng.choice(all_pos))
            store = store_df.iloc[pos]
            opening = pd.Timestamp(store["opening_date"])
            span = max(0, (self.today - opening).days)
            trans_date = opening + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            amount = round(float(self.rng.uniform(50, 3000)), 2)

            roll = self.rng.random()
            if roll < DIRTY_RATE:
                amount = np.nan                       # NULL amount
            elif roll < 2 * DIRTY_RATE:
                amount = 0.0 if self.rng.random() < 0.5 else -amount  # non-positive amount
            elif roll < 3 * DIRTY_RATE:
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 31)))  # before opening

            records.append(
                {
                    "trans_date": trans_date.normalize(),
                    "store_key": int(store["store_key"]),
                    "store_id": str(store["store_id"]),
                    "amount": amount,
                    "biz_id": str(self.rng.choice(biz_ids)),
                }
            )

        sales = pd.DataFrame(records, columns=SALES_COLUMNS)

        n_dup = int(round(num_sales * DUPLICATE_RATE))
        if n_dup > 0:
            dup_idx = self.rng.integers(0, len(sales), size=n_dup)
            sales = pd.concat([sales, sales.iloc[dup_idx]], ignore_index=True)

        seed = int(self.rng.integers(0, 2**31 - 1))
        sales = sales.sample(frac=1, random_state=seed).reset_index(drop=True)
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        return sales
