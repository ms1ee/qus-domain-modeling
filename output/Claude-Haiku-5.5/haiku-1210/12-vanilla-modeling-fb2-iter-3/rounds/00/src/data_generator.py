"""Simulated multi-source data generation for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = ["Luxora", "Aurelle", "Maison Verte", "Nordic Edge", "Kinetica", "Velour"]
REGIONS = ["North", "South", "East", "West"]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
A_VALUE_TYPES = ["High Value", "Standard Value"]
BIZ_IDS = ["BG-01", "BG-02", "BG-03"]

SALES_LOOKBACK_DAYS = 730
MIN_OPENING_DAYS = 900
MAX_OPENING_DAYS = 1200
OUTLIER_TRANS_RATE = 0.03
NEGATIVE_AMOUNT_RATE = 0.03
NULL_AMOUNT_RATE = 0.04


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers.")

        now = pd.Timestamp(datetime.now()).normalize()
        store_df = self._generate_stores(num_stores, now)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, now)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, now):
        rows = []
        for i in range(num_stores):
            region = REGIONS[i % len(REGIONS)]
            brand = BRAND_NAMES[i % len(BRAND_NAMES)]
            if i % 7 == 3:
                brand = None  # simulated missing brand, filled during cleansing
            opening_days = int(self._rng.integers(MIN_OPENING_DAYS, MAX_OPENING_DAYS))
            rows.append({
                "store_key": i + 1,
                "store_id": f"S{i + 1:04d}",
                "brand_name": brand,
                "org_path": f"HQ/{region}/Store-Group-{(i % 3) + 1}",
                "private_domain_type": PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)],
                "a_value_type": "High Value" if i % 2 == 0 else "Standard Value",
                "opening_date": now - pd.Timedelta(days=opening_days),
            })
        store_df = pd.DataFrame(rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_warehouses(self):
        rows = [{"biz_id": biz, "git_repo": f"wh-{biz.lower()}"} for biz in BIZ_IDS]
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_sales(self, store_df, warehouse_df, num_sales, now):
        num_stores = len(store_df)
        # Assign sales evenly (shuffled) across stores so every store has activity.
        positions = self._rng.permutation(np.arange(num_sales) % num_stores)

        store_keys = store_df["store_key"].to_numpy()[positions]
        store_ids = store_df["store_id"].to_numpy()[positions]
        opening_arr = pd.to_datetime(store_df["opening_date"]).to_numpy()[positions]

        days_ago = self._rng.integers(0, SALES_LOOKBACK_DAYS, num_sales)
        trans = (now - pd.to_timedelta(days_ago, unit="D")).to_numpy(dtype="datetime64[ns]")

        # Some transactions are dated before the store opened (outliers to be removed).
        outlier_mask = self._rng.random(num_sales) < OUTLIER_TRANS_RATE
        trans = np.where(outlier_mask, opening_arr - np.timedelta64(5, "D"), trans)

        amount = np.round(self._rng.uniform(50.0, 5000.0, num_sales), 2)
        neg_mask = self._rng.random(num_sales) < NEGATIVE_AMOUNT_RATE
        amount = np.where(neg_mask, -amount, amount)
        null_mask = self._rng.random(num_sales) < NULL_AMOUNT_RATE
        amount = np.where(null_mask, np.nan, amount)

        biz_choices = warehouse_df["biz_id"].to_numpy()
        biz_ids = self._rng.choice(biz_choices, num_sales)

        sales_df = pd.DataFrame({
            "store_key": store_keys,
            "store_id": store_ids,
            "biz_id": biz_ids,
            "trans_date": pd.to_datetime(trans),
            "amount": amount.astype(float),
        })
        return sales_df
