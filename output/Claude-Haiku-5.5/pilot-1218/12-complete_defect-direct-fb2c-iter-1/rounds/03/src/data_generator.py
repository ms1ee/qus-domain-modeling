"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Atelier",
    "Aurora Jewelry",
    "Velvet Timepiece",
    "Noble Cosmetics",
    "Crown Leather",
    "Sapphire Boutique",
]
REGIONS = ["East", "South", "North", "West", "Central"]
CITIES = ["Shanghai", "Shenzhen", "Beijing", "Chengdu", "Hangzhou", "Wuhan"]
PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Enterprise WeChat",
    "Brand App",
    "Community Group",
]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        now = pd.Timestamp(datetime.now()).normalize()

        store_df = self._generate_stores(num_stores, now)
        warehouse_df = self._generate_warehouse(num_stores)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, now)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    def _generate_stores(self, n, now):
        keys = np.arange(1, n + 1)
        store_id = np.array([f"S{k:04d}" for k in keys], dtype=object)

        brand = self.rng.choice(BRANDS, n).astype(object)
        missing_brand = self.rng.random(n) < 0.05
        brand[missing_brand] = None

        regions = self.rng.choice(REGIONS, n)
        cities = self.rng.choice(CITIES, n)
        depts = self.rng.integers(1, 6, n)
        org_path = np.array(
            [f"{r} Region/{c}/Store Dept {d}" for r, c, d in zip(regions, cities, depts)],
            dtype=object,
        )

        private_domain = self.rng.choice(PRIVATE_DOMAIN_TYPES, n)

        n_high = max(1, int(round(n * 0.4)))
        flags = np.array(["High Value"] * n_high + ["Normal"] * (n - n_high), dtype=object)
        self.rng.shuffle(flags)

        days_before = self.rng.integers(365 * 2, 365 * 6, n)
        opening = now - pd.to_timedelta(days_before, unit="D")

        return pd.DataFrame(
            {
                "store_key": keys,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_domain,
                "a_value_type": flags,
                "opening_date": pd.to_datetime(opening),
            }
        )

    def _generate_warehouse(self, num_stores):
        n_biz = max(1, num_stores // 2)
        biz_ids = [f"BIZ{i:03d}" for i in range(1, n_biz + 1)]
        git_repo = [f"WH{i:03d}" for i in range(1, n_biz + 1)]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": git_repo})

    def _generate_sales(self, store_df, warehouse_df, num_sales, now):
        if num_sales == 0:
            return pd.DataFrame(columns=["trans_date", "store_key", "amount", "biz_id"])

        high = store_df[store_df["a_value_type"] == "High Value"]
        candidate = high if not high.empty else store_df
        idx = self.rng.integers(0, len(candidate), num_sales)
        chosen = candidate.iloc[idx].reset_index(drop=True)

        openings = pd.to_datetime(chosen["opening_date"]).reset_index(drop=True)
        span = (now - openings).dt.days.clip(lower=1).to_numpy()
        offsets = np.floor(self.rng.random(num_sales) * span).astype(int)
        trans_date = openings + pd.to_timedelta(offsets, unit="D")

        amount = pd.Series(np.round(self.rng.lognormal(6.5, 0.6, num_sales), 2))
        biz = self.rng.choice(warehouse_df["biz_id"].to_numpy(), num_sales)

        sales = pd.DataFrame(
            {
                "trans_date": trans_date,
                "store_key": chosen["store_key"].to_numpy(),
                "amount": amount,
                "biz_id": biz,
            }
        )

        # Inject a small share of dirty records to exercise the cleansing logic.
        n_dirty = int(round(num_sales * 0.05))
        for k in range(n_dirty):
            i = int(self.rng.integers(0, num_sales))
            kind = k % 3
            if kind == 0:
                sales.loc[i, "amount"] = np.nan
            elif kind == 1:
                sales.loc[i, "amount"] = 0.0
            else:
                days = int(self.rng.integers(1, 30))
                sales.loc[i, "trans_date"] = openings.iloc[i] - pd.Timedelta(days=days)

        if n_dirty > 0:
            dup_idx = self.rng.integers(0, num_sales, n_dirty)
            duplicates = sales.iloc[dup_idx].copy()
            sales = pd.concat([sales, duplicates], ignore_index=True)

        sales = sales.sample(frac=1, random_state=int(self.rng.integers(0, 2**31 - 1)))
        return sales.reset_index(drop=True)
