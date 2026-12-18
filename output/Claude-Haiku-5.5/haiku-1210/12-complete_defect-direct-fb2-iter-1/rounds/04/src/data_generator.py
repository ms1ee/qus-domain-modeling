"""Simulated multi-source data generator for high-value retail brand store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
VALUE_TYPES = [HIGH_VALUE_TYPE, "Normal Value", "Low Value"]
VALUE_TYPE_PROBS = [0.4, 0.35, 0.25]
BRANDS = [
    "Luxe Atelier",
    "Maison Aurora",
    "Crown Jewel",
    "Velvet Lane",
    "Opal Boutique",
    "Noble Thread",
]
REGIONS = ["North", "South", "East", "West"]
PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Official Account",
    "Mobile App",
    "Enterprise WeChat",
]
BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")
        store_df = self._generate_store_table(num_stores)
        sales_df = self._generate_sales_table(store_df, num_sales)
        warehouse_df = self._generate_warehouse_table()
        return store_df, sales_df, warehouse_df

    def _generate_store_table(self, n):
        rng = self._rng
        today = pd.Timestamp(datetime.now()).normalize()

        store_key = np.arange(1, n + 1)
        store_id = np.array([f"S{k:05d}" for k in store_key], dtype=object)

        brand = rng.choice(BRANDS, size=n).astype(object)
        brand[rng.random(n) < 0.1] = None  # simulate empty brand names

        org_path = np.array(
            [
                f"HQ/{REGIONS[rng.integers(len(REGIONS))]}/Zone-{rng.integers(1, 6)}/{sid}"
                for sid in store_id
            ],
            dtype=object,
        )
        private_domain = rng.choice(PRIVATE_DOMAIN_TYPES, size=n).astype(object)
        value_type = rng.choice(VALUE_TYPES, size=n, p=VALUE_TYPE_PROBS).astype(object)
        value_type[0] = HIGH_VALUE_TYPE  # guarantee at least one high-value store

        days_back = rng.integers(365 * 2, 365 * 5, size=n)
        opening = today.to_datetime64() - days_back.astype("timedelta64[D]")

        return pd.DataFrame(
            {
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_domain,
                "a_value_type": value_type,
                "opening_date": pd.to_datetime(opening),
            }
        )

    def _generate_sales_table(self, store_df, n):
        rng = self._rng
        today = pd.Timestamp(datetime.now()).normalize()

        idx = rng.integers(0, len(store_df), size=n)
        opening = pd.to_datetime(store_df["opening_date"]).to_numpy()[idx]
        span_days = (today.to_datetime64() - opening) / np.timedelta64(1, "D")
        span_days = np.maximum(span_days, 1.0)
        offset = np.floor(rng.random(n) * span_days).astype(int)
        trans = opening + offset * np.timedelta64(1, "D")

        amount = rng.uniform(50, 1500, n).round(2)
        k = max(1, int(n * 0.03))

        # Missing amounts (removed during cleansing)
        null_idx = rng.choice(n, size=k, replace=False)
        amount[null_idx] = np.nan

        # Non-positive amounts (outliers)
        nonpos_idx = rng.choice(n, size=k, replace=False)
        amount[nonpos_idx] = -rng.uniform(1, 100, k).round(2)

        # Transactions before store opening date (outliers)
        early_idx = rng.choice(n, size=k, replace=False)
        trans[early_idx] = opening[early_idx] - rng.integers(1, 30, k) * np.timedelta64(1, "D")

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans),
                "store_key": store_df["store_key"].to_numpy()[idx],
                "amount": amount.astype(float),
                "biz_id": rng.choice(BIZ_IDS, size=n).astype(object),
            }
        )

        # Duplicate records (removed during deduplication)
        dup_idx = rng.choice(n, size=k, replace=False)
        sales = pd.concat([sales, sales.iloc[dup_idx]], ignore_index=True)
        sales = sales.iloc[rng.permutation(len(sales))].reset_index(drop=True)
        return sales

    def _generate_warehouse_table(self):
        return pd.DataFrame(
            {
                "biz_id": BIZ_IDS,
                "git_repo": [f"WH-{biz}" for biz in BIZ_IDS],
            }
        )
