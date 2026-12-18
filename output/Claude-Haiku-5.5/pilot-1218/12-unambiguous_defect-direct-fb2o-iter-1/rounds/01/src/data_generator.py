"""Simulated multi-source data generator for high-value retail store analytics."""
from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewelry",
    "Velvet Watch",
    "Maison Lune",
    "Noble Crest",
]
PRIVATE_DOMAIN_TYPES = [
    "Mini Program",
    "Official Account",
    "Community Group",
    "Live Room",
]
# Private domain types treated as relevant for high-value store analysis.
# The PRD does not enumerate them, so all configured private domain types qualify;
# the filter therefore applies the high-value condition without dropping stores.
RELEVANT_PRIVATE_DOMAIN_TYPES = list(PRIVATE_DOMAIN_TYPES)
HIGH_VALUE_LABEL = "High Value"
NORMAL_VALUE_LABEL = "Normal Value"
REGIONS = ["East", "South", "North", "West"]
BUSINESS_GROUPS = ["BG01", "BG02", "BG03", "BG04"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        now = pd.Timestamp(datetime.now()).normalize()
        warehouse_df = self._generate_warehouses()
        store_df = self._generate_stores(num_stores, now)
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df, now)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _generate_warehouses(self):
        git_repos = [f"warehouse-{i + 1:02d}" for i in range(len(BUSINESS_GROUPS))]
        return pd.DataFrame({"biz_id": list(BUSINESS_GROUPS), "git_repo": git_repos})

    def _generate_stores(self, num_stores, now):
        rng = self._rng
        n = num_stores
        store_key = np.arange(1, n + 1)
        store_id = [f"ST{k:05d}" for k in store_key]

        brand = np.array(rng.choice(BRAND_NAMES, size=n), dtype=object)
        blank_mask = rng.random(n) < 0.05
        brand[blank_mask] = ""  # simulate missing brand names

        regions = rng.choice(REGIONS, size=n)
        org_path = [f"HQ/{region}/{sid}" for region, sid in zip(regions, store_id)]

        private_type = np.array(rng.choice(PRIVATE_DOMAIN_TYPES, size=n), dtype=object)
        a_value = np.where(
            rng.random(n) < 0.6, HIGH_VALUE_LABEL, NORMAL_VALUE_LABEL
        ).astype(object)
        # Guarantee at least one qualifying high-value store.
        private_type[0] = RELEVANT_PRIVATE_DOMAIN_TYPES[0]
        a_value[0] = HIGH_VALUE_LABEL

        opening_days = rng.integers(400, 1500, size=n)
        opening_date = now - pd.to_timedelta(opening_days, unit="D")

        return pd.DataFrame(
            {
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_type,
                "a_value_type": a_value,
                "opening_date": pd.to_datetime(opening_date),
            }
        )

    def _generate_sales(self, num_sales, store_df, warehouse_df, now):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        rng = self._rng
        n = num_sales
        store_idx = rng.integers(0, len(store_df), size=n)
        store_keys = store_df["store_key"].to_numpy()[store_idx]
        opening = pd.DatetimeIndex(pd.to_datetime(store_df["opening_date"].to_numpy()[store_idx]))

        span_days = np.maximum(np.asarray((now - opening).days), 1)
        offsets = (rng.random(n) * span_days).astype(int)
        trans = (opening + pd.to_timedelta(offsets, unit="D")).normalize()

        # Simulated outliers: transactions earlier than the store opening date.
        early_mask = rng.random(n) < 0.02
        trans = trans - pd.to_timedelta(np.where(early_mask, 60, 0), unit="D")

        amount = np.round(rng.uniform(50, 20000, size=n), 2).astype(float)
        # Simulated NULL amounts.
        amount[rng.random(n) < 0.02] = np.nan
        # Simulated non-positive amounts.
        neg_mask = rng.random(n) < 0.02
        amount[neg_mask] = -np.abs(amount[neg_mask])

        biz_ids = np.array(
            rng.choice(warehouse_df["biz_id"].to_numpy(), size=n), dtype=object
        )

        df = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans),
                "store_key": store_keys,
                "amount": amount,
                "biz_id": biz_ids,
            }
        )

        # Simulated duplicate records.
        dup_count = max(1, int(round(n * 0.03)))
        dup_idx = rng.integers(0, n, size=dup_count)
        df = pd.concat([df, df.iloc[dup_idx]], ignore_index=True)
        return df[columns]
