"""Simulated multi-source data generator for high-value store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Lumiere", "Aurora Jewels", "Velvet Atelier", "Maison Orr",
        "Crest & Co", "Solace Watches", "Ember Leather", "Halcyon Beauty",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    HIGH_VALUE_LABEL = "High Value"
    VALUE_TYPES = ["High Value", "Medium", "Low"]
    VALUE_TYPE_PROBS = [0.4, 0.35, 0.25]
    BIZ_IDS = [f"BG{i:03d}" for i in range(1, 6)]
    REGIONS = ["North", "South", "East", "West"]
    CITIES = ["Shanghai", "Beijing", "Shenzhen", "Chengdu", "Hangzhou"]

    OPENING_START = pd.Timestamp("2018-01-01")
    OPENING_SPAN_DAYS = 1460

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n):
        rng = self._rng
        keys = np.arange(1, n + 1)
        store_ids = [f"S{k:04d}" for k in keys]

        brands = rng.choice(self.BRANDS, size=n).astype(object)
        missing_brand = rng.random(n) < 0.1
        brands[missing_brand] = None

        org_path = [
            f"{self.REGIONS[i % len(self.REGIONS)]}/"
            f"{self.CITIES[int(rng.integers(0, len(self.CITIES)))]}/Store{k:04d}"
            for i, k in enumerate(keys)
        ]

        private_domain = rng.choice(self.PRIVATE_DOMAIN_TYPES, size=n)
        value_type = rng.choice(self.VALUE_TYPES, size=n, p=self.VALUE_TYPE_PROBS)

        # Guarantee at least one fully valid high-value store.
        value_type[0] = self.HIGH_VALUE_LABEL
        private_domain[0] = "Headquarters Direct"

        offsets = rng.integers(0, self.OPENING_SPAN_DAYS, size=n)
        opening = self.OPENING_START + pd.to_timedelta(offsets, unit="D")

        return pd.DataFrame({
            "store_key": keys,
            "store_id": store_ids,
            "brand_name": brands,
            "org_path": org_path,
            "private_domain_type": private_domain,
            "a_value_type": value_type,
            "opening_date": pd.to_datetime(opening),
        })

    def _generate_warehouses(self):
        return pd.DataFrame({
            "biz_id": self.BIZ_IDS,
            "git_repo": [f"git-wh-{i:02d}" for i in range(1, len(self.BIZ_IDS) + 1)],
        })

    def _generate_sales(self, store_df, m):
        rng = self._rng
        candidates = store_df[store_df["a_value_type"] == self.HIGH_VALUE_LABEL]
        if candidates.empty:
            candidates = store_df
        cand_count = len(candidates)

        if m == 0:
            return pd.DataFrame(columns=["trans_date", "store_key", "amount", "biz_id"])

        today = pd.Timestamp(datetime.now().date())
        opening_idx = pd.DatetimeIndex(pd.to_datetime(candidates["opening_date"]))
        span = np.maximum((today - opening_idx).days.to_numpy(), 1)
        keys = candidates["store_key"].to_numpy()

        pos = rng.integers(0, cand_count, size=m)
        offsets = (rng.random(m) * span[pos]).astype(int)
        trans = opening_idx[pos] + pd.to_timedelta(offsets, unit="D")

        sales = pd.DataFrame({
            "trans_date": pd.to_datetime(np.asarray(trans)),
            "store_key": keys[pos],
            "amount": rng.uniform(1000, 50000, size=m).round(2),
            "biz_id": rng.choice(self.BIZ_IDS, size=m),
        })

        # Inject dirty records: null amounts, non-positive amounts, pre-opening dates.
        n_null = max(1, int(m * 0.03))
        n_neg = max(1, int(m * 0.02))
        n_early = max(1, int(m * 0.02))
        idx = rng.permutation(m)
        null_idx = idx[:n_null]
        neg_idx = idx[n_null:n_null + n_neg]
        early_idx = idx[n_null + n_neg:n_null + n_neg + n_early]

        sales["amount"] = sales["amount"].astype(float)
        sales.loc[sales.index[null_idx], "amount"] = np.nan
        sales.loc[sales.index[neg_idx], "amount"] = 0.0
        early_rows = sales.index[early_idx]
        early_store_open = pd.Series(
            opening_idx[pos[early_idx]], index=early_rows
        )
        sales.loc[early_rows, "trans_date"] = early_store_open - pd.Timedelta(days=30)

        # Inject duplicate records sharing (biz_id, trans_date, store_id).
        n_dup = max(1, int(m * 0.03))
        dup_rows = sales.sample(n=min(n_dup, len(sales)),
                                random_state=int(rng.integers(0, 2**31 - 1))).copy()
        dup_rows["amount"] = dup_rows["amount"] * 0.9
        sales = pd.concat([sales, dup_rows], ignore_index=True)

        sales = sales.sample(frac=1.0, random_state=int(rng.integers(0, 2**31 - 1)))
        return sales.reset_index(drop=True)
