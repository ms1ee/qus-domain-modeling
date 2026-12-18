"""Simulated multi-source data generator for high-value retail store analytics."""

import random

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier", "Aurora Jewels", "Velvet Timepiece", "Noble Cosmetics",
        "Crest Leather", "Maison Silk", "Orient Pearl", "Sterling Boutique",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai/Flagship",
        "HQ/East/Hangzhou/Mall",
        "HQ/North/Beijing/Central",
        "HQ/South/Shenzhen/Harbor",
        "HQ/West/Chengdu/Plaza",
        "HQ/South/Guangzhou/Tower",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Mini Program", "Official Account", "Enterprise WeChat", "App Membership",
    ]
    VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
    VALUE_TYPE_WEIGHTS = [0.5, 0.3, 0.2]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.py_rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n):
        value_types = np.array(
            self.rng.choice(self.VALUE_TYPES, size=n, p=self.VALUE_TYPE_WEIGHTS),
            dtype=object,
        )
        # Guarantee at least a couple of high-value stores for meaningful analysis.
        value_types[0] = "High Value"
        if n > 1:
            value_types[1] = "High Value"

        brands = np.array(self.rng.choice(self.BRANDS, size=n), dtype=object)
        missing_brand = self.rng.random(n) < 0.05
        brands[missing_brand] = None

        org_paths = self.rng.choice(self.ORG_PATHS, size=n)
        domain_types = self.rng.choice(self.PRIVATE_DOMAIN_TYPES, size=n)

        start = pd.Timestamp("2019-01-01")
        opening_offsets = self.rng.integers(0, 1096, size=n)
        opening_dates = start + pd.to_timedelta(opening_offsets, unit="D")

        store_keys = np.arange(1001, 1001 + n, dtype=np.int64)
        store_ids = [f"S{i + 1:05d}" for i in range(n)]

        return pd.DataFrame({
            "store_key": store_keys,
            "store_id": store_ids,
            "brand_name": brands,
            "org_path": org_paths,
            "private_domain_type": domain_types,
            "a_value_type": value_types,
            "opening_date": pd.to_datetime(np.asarray(opening_dates)),
        })

    def _generate_warehouses(self):
        biz_ids = list(self.BIZ_IDS)
        git_repos = [f"git-repo-{biz[-3:]}" for biz in biz_ids]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": git_repos})

    def _generate_sales(self, n, store_df, warehouse_df):
        if n == 0:
            return pd.DataFrame(columns=["trans_date", "store_key", "amount", "biz_id"])

        store_idx = self.rng.integers(0, len(store_df), size=n)
        store_keys = store_df["store_key"].to_numpy(dtype=np.int64)[store_idx]
        openings = pd.to_datetime(store_df["opening_date"]).to_numpy().astype("datetime64[ns]")[store_idx]

        # Normal transactions: within the last three years up to today.
        base = (pd.Timestamp.now().normalize() - pd.Timedelta(days=1095)).to_datetime64().astype("datetime64[ns]")
        normal_days = self.rng.integers(0, 1096, size=n).astype("timedelta64[D]").astype("timedelta64[ns]")
        normal_dates = base + normal_days

        # Outlier: a small share of transactions dated before the store opening date.
        early_mask = self.rng.random(n) < 0.03
        early_offsets = self.rng.integers(1, 30, size=n).astype("timedelta64[D]").astype("timedelta64[ns]")
        early_dates = openings - early_offsets
        trans_dates = np.where(early_mask, early_dates, normal_dates).astype("datetime64[ns]")

        amounts = np.round(self.rng.uniform(30, 2000, size=n), 2)
        # Outlier: non-positive amounts.
        bad_amount_mask = self.rng.random(n) < 0.03
        amounts = np.where(bad_amount_mask, -np.round(self.rng.uniform(0, 100, size=n), 2), amounts)
        # Missing values: NULL amounts.
        null_mask = self.rng.random(n) < 0.03
        amounts = np.where(null_mask, np.nan, amounts).astype(float)

        biz_choices = warehouse_df["biz_id"].to_numpy()
        biz_ids = biz_choices[self.rng.integers(0, len(biz_choices), size=n)]

        sales = pd.DataFrame({
            "trans_date": pd.to_datetime(trans_dates),
            "store_key": store_keys,
            "amount": amounts,
            "biz_id": biz_ids,
        })

        # Simulate repeated ingestion: overwrite some rows with copies of other rows,
        # keeping the total number of rows exactly n.
        if n >= 2:
            dup_count = min(max(int(round(n * 0.05)), 1), n - 1)
            dup_targets = self.rng.choice(n, size=dup_count, replace=False)
            candidates = np.setdiff1d(np.arange(n), dup_targets)
            dup_sources = self.rng.choice(candidates, size=dup_count, replace=True)
            row_map = np.arange(n)
            row_map[dup_targets] = dup_sources
            sales = sales.iloc[row_map].reset_index(drop=True)

        sales = sales.sample(frac=1.0, random_state=self.seed).reset_index(drop=True)
        return sales
