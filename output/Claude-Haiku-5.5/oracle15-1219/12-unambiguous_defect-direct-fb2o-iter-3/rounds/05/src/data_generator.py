"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd


PRIVATE_DOMAIN_TYPES = [
    "Official Mall",
    "Mini Program",
    "Community Group",
    "Live Streaming",
    "Public Account",
]
BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
BRANDS = ["Luxe Atelier", "Aurora Jewels", "Velvet Timepiece", "Noble Leather", "Crystal Bloom"]
ORG_PATHS = [
    "HQ/East/Shanghai/Flagship",
    "HQ/East/Hangzhou/Mall",
    "HQ/North/Beijing/Central",
    "HQ/South/Shenzhen/Premium",
    "HQ/West/Chengdu/Outlet",
]
HIGH_VALUE_TYPE = "High Value"
STANDARD_VALUE_TYPE = "Standard Value"


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        today = pd.Timestamp(datetime.now()).normalize()
        store_df = self._generate_stores(int(num_stores), today)
        sales_df = self._generate_sales(int(num_sales), store_df, today)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n, today):
        store_key = np.arange(1, n + 1)
        store_id = [f"S{k:04d}" for k in store_key]
        brand = np.array(self.rng.choice(BRANDS, size=n), dtype=object)
        missing_brand = self.rng.random(n) < 0.1
        brand[missing_brand] = None
        org_path = [ORG_PATHS[int(i)] for i in self.rng.integers(0, len(ORG_PATHS), size=n)]
        private_domain_type = [PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)] for i in range(n)]
        a_value_type = [HIGH_VALUE_TYPE if i % 2 == 0 else STANDARD_VALUE_TYPE for i in range(n)]
        # Opening dates roughly 2.5 to 3 years ago so that the 2-year sales window follows opening.
        offsets = self.rng.integers(912, 1095, size=n)
        opening_date = [today - timedelta(days=int(d)) for d in offsets]
        return pd.DataFrame({
            "store_key": store_key,
            "store_id": store_id,
            "brand_name": brand,
            "org_path": org_path,
            "private_domain_type": private_domain_type,
            "a_value_type": a_value_type,
            "opening_date": pd.to_datetime(opening_date),
        })

    def _generate_sales(self, n, store_df, today):
        if n <= 0 or store_df.empty:
            return pd.DataFrame(columns=["trans_date", "store_key", "amount", "biz_id"])

        opening_lookup = dict(zip(store_df["store_key"], store_df["opening_date"]))
        keys = store_df["store_key"].to_numpy()

        chosen_keys = self.rng.choice(keys, size=n)
        day_offsets = self.rng.integers(0, 730, size=n)
        trans_dates = [today - timedelta(days=int(d)) for d in day_offsets]
        amounts = np.round(self.rng.uniform(50, 2000, size=n), 2).astype(float)
        biz_ids = self.rng.choice(BIZ_IDS, size=n)

        # Simulated outliers and missing values.
        r = self.rng.random(n)
        # Amount NULL (about 3%).
        amounts[r < 0.03] = np.nan
        # Non-positive amount (about 3%).
        neg_mask = (r >= 0.03) & (r < 0.06)
        amounts[neg_mask] = -np.abs(amounts[neg_mask]) * 0.1
        # Transaction dated before store opening (about 3%).
        early_mask = (r >= 0.06) & (r < 0.09)
        for idx in np.where(early_mask)[0]:
            opening = pd.Timestamp(opening_lookup[chosen_keys[idx]])
            trans_dates[idx] = opening - timedelta(days=30)

        sales = pd.DataFrame({
            "trans_date": pd.to_datetime(trans_dates),
            "store_key": chosen_keys,
            "amount": amounts,
            "biz_id": biz_ids,
        })

        # Duplicate records (about 5% of rows).
        dup_count = max(1, int(round(n * 0.05)))
        dup_rows = sales.sample(n=min(dup_count, len(sales)), replace=True,
                                random_state=int(self.rng.integers(0, 1_000_000)))
        sales = pd.concat([sales, dup_rows], ignore_index=True)
        sales = sales.sample(frac=1.0, random_state=int(self.rng.integers(0, 1_000_000)))
        return sales.reset_index(drop=True)

    def _generate_warehouses(self):
        return pd.DataFrame({
            "biz_id": BIZ_IDS,
            "git_repo": [f"warehouse-repo-{i + 1:02d}" for i in range(len(BIZ_IDS))],
        })
