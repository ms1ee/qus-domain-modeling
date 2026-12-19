"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Aurora Luxe", "Velvet Atelier", "Crown & Co", "Lumina Jewels",
        "Sable Fashion", "Ember Beauty", "Maison Verde", "Nova Timepieces",
    ]
    REGIONS = ["North", "South", "East", "West"]
    CITIES = ["Shanghai", "Beijing", "Shenzhen", "Chengdu", "Hangzhou"]
    MALLS = ["Central Plaza", "Riverside Mall", "Grand Center", "Harbor City"]
    PRIVATE_DOMAIN_TYPES = ["WeChat Mini Program", "Enterprise WeChat", "App Membership"]
    NUM_BUSINESS_GROUPS = 5
    HIGH_VALUE_RATIO = 0.4
    NULL_RATIO = 0.03
    NON_POSITIVE_RATIO = 0.03
    EARLY_DATE_RATIO = 0.03
    DUPLICATE_RATIO = 0.03
    MIN_AMOUNT = 50.0
    MAX_AMOUNT = 2000.0

    def __init__(self):
        self.rng = np.random.default_rng()

    def _sample_idx(self, n, ratio):
        """Return a random set of distinct row indices of roughly `ratio` size."""
        if n == 0:
            return np.array([], dtype=int)
        k = min(n, max(1, int(n * ratio)))
        return self.rng.choice(n, size=k, replace=False)

    def generate_all_data(self, num_stores, num_sales):
        """Generate simulated tables.

        Returns:
            (store_df, sales_df, warehouse_df) as pandas DataFrames.
        """
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be a non-negative integer")

        today = pd.Timestamp(datetime.now().date())

        # ---------------- Store dimension table ----------------
        store_keys = np.arange(1, num_stores + 1)
        n_high = max(1, int(round(num_stores * self.HIGH_VALUE_RATIO)))
        n_high = min(n_high, num_stores)
        a_value_types = np.array(
            ["High Value"] * n_high + ["Standard Value"] * (num_stores - n_high),
            dtype=object,
        )
        self.rng.shuffle(a_value_types)

        brands = [
            None if self.rng.random() < 0.1 else str(self.rng.choice(self.BRANDS))
            for _ in range(num_stores)
        ]
        org_paths = [
            f"{self.rng.choice(self.REGIONS)}/{self.rng.choice(self.CITIES)}/"
            f"{self.rng.choice(self.MALLS)}"
            for _ in range(num_stores)
        ]
        private_domains = [str(self.rng.choice(self.PRIVATE_DOMAIN_TYPES)) for _ in range(num_stores)]
        opening_offsets = self.rng.integers(365, 1501, size=num_stores)
        opening_dates = (today - pd.to_timedelta(opening_offsets, unit="D")).values

        store_df = pd.DataFrame({
            "store_key": store_keys,
            "store_id": [f"S{k:05d}" for k in store_keys],
            "brand_name": brands,
            "org_path": org_paths,
            "private_domain_type": private_domains,
            "a_value_type": a_value_types,
            "opening_date": pd.to_datetime(opening_dates),
        })

        # ---------------- Warehouse information table ----------------
        biz_ids = [f"BG{i:03d}" for i in range(1, self.NUM_BUSINESS_GROUPS + 1)]
        warehouse_df = pd.DataFrame({
            "biz_id": biz_ids,
            "git_repo": [f"wh-repo-{i:02d}" for i in range(1, self.NUM_BUSINESS_GROUPS + 1)],
        })

        # ---------------- Sales detail table ----------------
        n = int(num_sales)
        if n == 0:
            sales_df = pd.DataFrame(columns=["trans_date", "store_key", "amount", "biz_id"])
            return store_df, sales_df, warehouse_df

        store_idx = self.rng.integers(0, num_stores, size=n)
        chosen_open = store_df["opening_date"].to_numpy()[store_idx]
        span_days = (today.to_datetime64() - chosen_open).astype("timedelta64[D]").astype(int)
        day_offsets = np.floor(self.rng.random(n) * (span_days + 1)).astype(int)
        trans = chosen_open + day_offsets.astype("timedelta64[D]")

        amounts = np.round(self.rng.uniform(self.MIN_AMOUNT, self.MAX_AMOUNT, size=n), 2)
        biz_arr = self.rng.choice(biz_ids, size=n)

        # Inject anomalies for cleansing to handle
        null_idx = self._sample_idx(n, self.NULL_RATIO)
        amounts[null_idx] = np.nan

        neg_idx = self._sample_idx(n, self.NON_POSITIVE_RATIO)
        for i in neg_idx:
            if np.isnan(amounts[i]):
                continue
            amounts[i] = 0.0 if self.rng.random() < 0.5 else -abs(amounts[i])

        early_idx = self._sample_idx(n, self.EARLY_DATE_RATIO)
        if len(early_idx) > 0:
            back_days = self.rng.integers(1, 60, size=len(early_idx)).astype("timedelta64[D]")
            trans[early_idx] = chosen_open[early_idx] - back_days

        sales_df = pd.DataFrame({
            "trans_date": pd.to_datetime(trans),
            "store_key": store_keys[store_idx],
            "amount": amounts.astype(float),
            "biz_id": biz_arr,
        })

        # Duplicate some records to exercise deduplication
        dup_idx = self._sample_idx(n, self.DUPLICATE_RATIO)
        if len(dup_idx) > 0:
            sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx]], ignore_index=True)

        sales_df = sales_df.iloc[self.rng.permutation(len(sales_df))].reset_index(drop=True)
        return store_df, sales_df, warehouse_df
