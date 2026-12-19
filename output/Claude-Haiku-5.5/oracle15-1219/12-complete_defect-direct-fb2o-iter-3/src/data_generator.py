"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Avenue",
        "Aurora Jewelry",
        "Velvet Thread",
        "Noble Timepiece",
        "Crystal Atelier",
        "Ivory Boutique",
        "Summit Outdoor",
        "Maison Lumiere",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "WeChat Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "Membership App",
    ]
    REGIONS = ["North", "South", "East", "West"]
    VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
    VALUE_PROBS = [0.4, 0.35, 0.25]
    NUM_WAREHOUSES = 5
    DUPLICATE_RATIO = 0.03

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0 or num_sales <= 0:
            raise ValueError("num_stores and num_sales must be positive integers")

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n):
        today = pd.Timestamp(datetime.now().date())
        keys = np.arange(1, n + 1)

        value_types = self.rng.choice(self.VALUE_TYPES, size=n, p=self.VALUE_PROBS).astype(object)
        # Guarantee at least a couple of high-value stores for the pipeline.
        value_types[: min(2, n)] = "High Value"

        brands = self.rng.choice(self.BRANDS, size=n).astype(object)
        missing = self.rng.random(n) < 0.08
        empty_str = missing & (self.rng.random(n) < 0.5)
        brands[missing] = None
        brands[empty_str] = ""

        opening_offsets = self.rng.integers(400, 1200, size=n)
        opening = today - pd.to_timedelta(opening_offsets, unit="D")

        regions = self.rng.choice(self.REGIONS, size=n)
        cities = self.rng.integers(1, 6, size=n)
        districts = self.rng.integers(1, 4, size=n)
        org_path = [
            f"{r}/City{c:02d}/District{d:02d}" for r, c, d in zip(regions, cities, districts)
        ]

        store_df = pd.DataFrame(
            {
                "store_key": keys,
                "store_id": [f"S{k:05d}" for k in keys],
                "brand_name": brands,
                "org_path": org_path,
                "private_domain_type": self.rng.choice(self.PRIVATE_DOMAIN_TYPES, size=n),
                "a_value_type": value_types,
                "opening_date": pd.to_datetime(opening),
            }
        )
        return store_df

    def _generate_warehouses(self):
        ids = [f"B{k:03d}" for k in range(1, self.NUM_WAREHOUSES + 1)]
        return pd.DataFrame(
            {
                "biz_id": ids,
                "git_repo": [f"repo-warehouse-{k:02d}" for k in range(1, self.NUM_WAREHOUSES + 1)],
            }
        )

    def _generate_sales(self, n, store_df, warehouse_df):
        today = pd.Timestamp(datetime.now().date())
        store_keys = store_df["store_key"].to_numpy()
        openings = store_df.set_index("store_key")["opening_date"]

        chosen_keys = self.rng.choice(store_keys, size=n)
        chosen_keys[0] = store_keys[0]
        if n > 1:
            chosen_keys[1] = store_keys[min(1, len(store_keys) - 1)]

        open_dates = pd.to_datetime(openings.loc[chosen_keys].to_numpy())
        open_series = pd.Series(open_dates)
        days_avail = np.maximum((today - open_series).dt.days.to_numpy(), 1)
        offsets = (self.rng.random(n) * days_avail).astype(int)
        trans_dates = open_series + pd.to_timedelta(offsets, unit="D")

        amounts = self.rng.lognormal(mean=7.0, sigma=0.8, size=n).round(2).astype(float)

        null_mask = self.rng.random(n) < 0.02
        neg_mask = self.rng.random(n) < 0.01
        pre_open_mask = self.rng.random(n) < 0.01

        # Keep the first two rows valid so high-value stores always have data.
        null_mask[:2] = False
        neg_mask[:2] = False
        pre_open_mask[:2] = False

        amounts[neg_mask] = -np.abs(amounts[neg_mask])
        amounts[null_mask] = np.nan

        trans_dates = pd.DatetimeIndex(trans_dates)
        pre = np.asarray(pre_open_mask)
        if pre.any():
            shift = pd.to_timedelta(self.rng.integers(1, 31, size=int(pre.sum())), unit="D")
            shifted = trans_dates[pre] - shift
            trans_values = trans_dates.to_numpy().copy()
            trans_values[pre] = shifted.to_numpy()
            trans_dates = pd.DatetimeIndex(trans_values)

        amounts[:2] = np.round(np.abs(amounts[:2]) + 100.0, 2)

        biz_ids = self.rng.choice(warehouse_df["biz_id"].to_numpy(), size=n)

        sales_df = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans_dates),
                "store_key": chosen_keys,
                "amount": amounts,
                "biz_id": biz_ids,
            }
        )

        n_dup = int(n * self.DUPLICATE_RATIO)
        if n_dup > 0:
            dup_idx = self.rng.choice(n, size=n_dup, replace=False)
            sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx]], ignore_index=True)

        perm = self.rng.permutation(len(sales_df))
        sales_df = sales_df.iloc[perm].reset_index(drop=True)
        return sales_df
