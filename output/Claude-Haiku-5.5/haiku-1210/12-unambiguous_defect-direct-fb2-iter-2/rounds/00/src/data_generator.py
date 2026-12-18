"""Simulated multi-source data generator for high-value store operations analytics."""
from __future__ import annotations

from datetime import datetime
from typing import Optional, Tuple

import numpy as np
import pandas as pd

BRANDS = [
    "Aurora Watch",
    "Maison Lin",
    "Velvet Atelier",
    "Crown Jewel",
    "Lumiere Beauty",
    "Oak and Ember",
]
PRIVATE_DOMAIN_TYPES = ["Mall", "Community", "Online", "Street"]
NON_HIGH_VALUE_TYPES = ["Normal Value", "Low Value"]
REGIONS = ["East", "South", "North", "West"]
CITIES = ["Shanghai", "Beijing", "Guangzhou", "Chengdu"]
WAREHOUSE_CODES = ["WH-SH-01", "WH-BJ-02", "WH-GZ-03", "WH-CD-04", "WH-WU-05"]
HISTORY_DAYS = 730


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores: int, num_sales: int) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses(num_stores)
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores: int, today: pd.Timestamp) -> pd.DataFrame:
        rows = []
        for i in range(num_stores):
            if i % 2 == 0:
                a_value_type = "High Value"
            else:
                a_value_type = NON_HIGH_VALUE_TYPES[(i // 2) % len(NON_HIGH_VALUE_TYPES)]
            private_domain_type = PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)]
            if i % 3 == 0:
                opening_days = 900
            else:
                opening_days = int(self.rng.integers(0, 701))
            # Simulated data quality issue: some brand names are missing.
            brand = None if i % 5 == 4 else BRANDS[int(self.rng.integers(len(BRANDS)))]
            region = REGIONS[i % len(REGIONS)]
            city = CITIES[i % len(CITIES)]
            rows.append({
                "store_key": 1000 + i,
                "store_id": f"S{i + 1:04d}",
                "brand_name": brand,
                "org_path": f"{region}/{city}/Store-{i + 1:04d}",
                "private_domain_type": private_domain_type,
                "a_value_type": a_value_type,
                "opening_date": today - pd.Timedelta(days=opening_days),
            })
        df = pd.DataFrame(rows)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self, num_stores: int) -> pd.DataFrame:
        count = min(len(WAREHOUSE_CODES), max(2, num_stores // 3 + 1))
        return pd.DataFrame({
            "biz_id": [f"BG{i + 1:03d}" for i in range(count)],
            "git_repo": WAREHOUSE_CODES[:count],
        })

    def _generate_sales(self, num_sales: int, store_df: pd.DataFrame,
                        warehouse_df: pd.DataFrame, today: pd.Timestamp) -> pd.DataFrame:
        n = num_sales
        num_stores = len(store_df)

        # Round-robin first so every store has at least one sale, then random.
        positions = np.empty(n, dtype=int)
        k = min(n, num_stores)
        positions[:k] = np.arange(k)
        if n > k:
            positions[k:] = self.rng.integers(0, num_stores, size=n - k)
        positions = self.rng.permutation(positions)

        days_back = self.rng.integers(0, HISTORY_DAYS + 1, size=n)
        trans_date = (today - pd.to_timedelta(days_back, unit="D")).values

        amount = self.rng.uniform(50, 5000, size=n).round(2)
        null_mask = self.rng.random(n) < 0.05
        amount[null_mask] = np.nan
        bad_mask = (~null_mask) & (self.rng.random(n) < 0.03)
        amount[bad_mask] = 0.0

        biz_choice = self.rng.integers(0, len(warehouse_df), size=n)
        biz_ids = warehouse_df["biz_id"].to_numpy()[biz_choice]
        store_keys = store_df["store_key"].to_numpy()[positions]

        sales = pd.DataFrame({
            "trans_date": pd.to_datetime(trans_date),
            "store_key": store_keys,
            "amount": amount,
            "biz_id": biz_ids,
        })

        # Simulated duplicate records for the deduplication step.
        dup_count = int(n * 0.05)
        if dup_count > 0:
            idx = self.rng.integers(0, n, size=dup_count)
            sales = pd.concat([sales, sales.iloc[idx]], ignore_index=True)
        return sales.reset_index(drop=True)
