"""Simulated multi-source data generation for high-value retail store analytics."""
from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Atelier",
    "Maison Aurora",
    "Crystal Boutique",
    "Velvet Lane",
    "Noble Timepiece",
    "Ivory Jewels",
    "Sapphire Couture",
    "Golden Hearth",
]
PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Official Account",
    "Enterprise WeCom",
    "App Member",
]
VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
VALUE_TYPE_PROBS = [0.5, 0.3, 0.2]
BUSINESS_GROUPS = ["BG01", "BG02", "BG03", "BG04", "BG05"]
OPENING_BASE_DATE = pd.Timestamp("2019-01-01")
OPENING_RANGE_DAYS = 1460
TRANS_RANGE_DAYS = 900


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(num_sales, store_df)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n):
        keys = np.arange(1, n + 1)
        store_ids = [f"S{k:05d}" for k in keys]

        brand = np.array(self.rng.choice(BRANDS, size=n), dtype=object)
        blank_mask = self.rng.random(n) < 0.1
        brand[blank_mask] = None

        regions = self.rng.integers(1, 5, size=n)
        cities = self.rng.integers(1, 9, size=n)
        org_path = [
            f"Region{r:02d}/City{c:02d}/Store{k:05d}"
            for r, c, k in zip(regions, cities, keys)
        ]

        private_domain = np.array(
            self.rng.choice(PRIVATE_DOMAIN_TYPES, size=n), dtype=object
        )

        value_type = np.array(
            self.rng.choice(VALUE_TYPES, size=n, p=VALUE_TYPE_PROBS), dtype=object
        )
        # Guarantee several high-value stores so the High Value filter always has data.
        value_type[: min(n, 2)] = "High Value"

        offsets = self.rng.integers(0, OPENING_RANGE_DAYS, size=n)
        opening = pd.to_datetime(
            [OPENING_BASE_DATE + pd.Timedelta(days=int(d)) for d in offsets]
        )

        return pd.DataFrame(
            {
                "store_key": keys.astype(int),
                "store_id": store_ids,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_domain,
                "a_value_type": value_type,
                "opening_date": opening,
            }
        )

    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": BUSINESS_GROUPS,
                "git_repo": [f"repo-{b.lower()}" for b in BUSINESS_GROUPS],
            }
        )

    def _generate_sales(self, n, store_df):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if n == 0:
            return pd.DataFrame(columns=columns)

        n_stores = len(store_df)
        store_keys = store_df["store_key"].to_numpy()
        openings = pd.to_datetime(store_df["opening_date"]).reset_index(drop=True)

        # Cover every store with at least one sale where possible, then random.
        cover = min(n, n_stores)
        idx = self.rng.integers(0, n_stores, size=n)
        idx[:cover] = np.arange(cover)
        chosen_store_keys = store_keys[idx]
        chosen_openings = pd.Series(openings.to_numpy()[idx])

        offsets = self.rng.integers(0, TRANS_RANGE_DAYS, size=n)
        trans_date = chosen_openings + pd.to_timedelta(offsets, unit="D")
        trans_date = trans_date.clip(upper=pd.Timestamp(datetime.now().date()))

        amount = np.round(self.rng.uniform(50, 5000, size=n), 2).astype(float)
        biz_id = np.array(self.rng.choice(BUSINESS_GROUPS, size=n), dtype=object)

        # Inject data-quality anomalies on rows beyond the coverage rows.
        candidates = np.arange(cover, n) if n > cover else np.arange(n)

        n_null = max(1, int(n * 0.03))
        null_idx = self.rng.choice(candidates, size=min(len(candidates), n_null), replace=False)
        amount[null_idx] = np.nan

        n_bad_amount = max(1, int(n * 0.03))
        bad_pool = np.setdiff1d(candidates, null_idx)
        if len(bad_pool) == 0:
            bad_pool = candidates
        bad_idx = self.rng.choice(bad_pool, size=min(len(bad_pool), n_bad_amount), replace=False)
        amount[bad_idx] = -np.round(self.rng.uniform(0, 100, size=len(bad_idx)), 2)

        n_early = max(1, int(n * 0.02))
        early_pool = np.setdiff1d(candidates, np.concatenate([null_idx, bad_idx]))
        if len(early_pool) == 0:
            early_pool = candidates
        early_idx = self.rng.choice(early_pool, size=min(len(early_pool), n_early), replace=False)
        early_days = self.rng.integers(1, 400, size=len(early_idx))
        early_dates = chosen_openings.iloc[early_idx].to_numpy() - pd.to_timedelta(
            early_days, unit="D"
        )
        trans_values = trans_date.to_numpy().copy()
        trans_values[early_idx] = early_dates

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans_values),
                "store_key": chosen_store_keys.astype(int),
                "amount": amount,
                "biz_id": biz_id,
            }
        )

        # Inject a few duplicate records for the deduplication stage.
        n_dup = max(1, int(n * 0.02))
        dup_rows = sales.sample(n=min(n, n_dup), random_state=None)
        sales = pd.concat([sales, dup_rows], ignore_index=True)
        sales = sales.sample(frac=1.0, random_state=None).reset_index(drop=True)
        return sales[columns]
