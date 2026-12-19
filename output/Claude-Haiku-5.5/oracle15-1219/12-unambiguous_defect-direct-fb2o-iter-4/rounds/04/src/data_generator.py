"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames:
    store_df     - store dimension table
    sales_df     - sales detail table (includes a few deliberately dirty rows
                   such as NULL amounts, non-positive amounts, transactions
                   before opening, and exact duplicates, so cleansing can be
                   exercised)
    warehouse_df - warehouse information table linked to sales via biz_id
"""

import numpy as np
import pandas as pd

HIGH_VALUE = "High Value"
NORMAL_VALUE = "Normal Value"
BRAND_NAMES = ["Luxe Atelier", "Crystal Jewel", "Maison Noir", "Aurora Watch", "Velvet Bloom"]
ORG_PATHS = [
    "East China/Shanghai/Huangpu",
    "East China/Hangzhou/Xihu",
    "South China/Shenzhen/Nanshan",
    "North China/Beijing/Chaoyang",
    "West China/Chengdu/Jinjiang",
]
PRIVATE_DOMAIN_TYPES = ["Private Domain Store", "Membership Store", "Community Store", "Mall Counter"]
A_VALUE_TYPES = [HIGH_VALUE, NORMAL_VALUE]
NUM_WAREHOUSE_GROUPS = 10
OPENING_START = "2018-01-01"
OPENING_END = "2022-12-31"
RECENT_WINDOW_DAYS = 730


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Store dimension table
    # ------------------------------------------------------------------
    def _generate_stores(self, n):
        rng = self.rng
        start = pd.Timestamp(OPENING_START)
        span = (pd.Timestamp(OPENING_END) - start).days

        brands = rng.choice(BRAND_NAMES, size=n).astype(object)
        brands[rng.random(n) < 0.05] = None  # empty brand names to be filled later

        org_paths = np.array(ORG_PATHS, dtype=object)[rng.integers(0, len(ORG_PATHS), n)]
        pdt = np.array(PRIVATE_DOMAIN_TYPES, dtype=object)[
            rng.integers(0, len(PRIVATE_DOMAIN_TYPES), n)
        ]
        avt = np.array(A_VALUE_TYPES, dtype=object)[np.where(rng.random(n) < 0.6, 0, 1)]

        # Guarantee at least one relevant high-value store.
        pdt[0] = PRIVATE_DOMAIN_TYPES[0]
        avt[0] = HIGH_VALUE

        openings = start.to_datetime64() + rng.integers(0, span + 1, n).astype("timedelta64[D]")
        keys = np.arange(1, n + 1)

        return pd.DataFrame({
            "store_key": keys,
            "store_id": [f"ST{k:05d}" for k in keys],
            "brand_name": brands,
            "org_path": org_paths,
            "private_domain_type": pdt,
            "a_value_type": avt,
            "opening_date": pd.to_datetime(openings),
        })

    # ------------------------------------------------------------------
    # Warehouse information table
    # ------------------------------------------------------------------
    def _generate_warehouses(self):
        idx = range(1, NUM_WAREHOUSE_GROUPS + 1)
        return pd.DataFrame({
            "biz_id": [f"BIZ{i:03d}" for i in idx],
            "git_repo": [f"wh-{i:03d}" for i in idx],
            "warehouse_name": [f"Warehouse {i:02d}" for i in idx],
        })

    # ------------------------------------------------------------------
    # Sales detail table
    # ------------------------------------------------------------------
    def _generate_sales(self, store_df, warehouse_df, num_sales):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if num_sales <= 0 or store_df.empty or warehouse_df.empty:
            return pd.DataFrame(columns=columns)

        rng = self.rng
        n = num_sales
        now = pd.Timestamp.now().normalize()
        now64 = now.to_datetime64()

        # Every store receives sales (round-robin, then shuffled).
        keys = np.resize(store_df["store_key"].to_numpy(), n)
        rng.shuffle(keys)

        openings = pd.to_datetime(
            store_df.set_index("store_key").loc[keys, "opening_date"]
        ).to_numpy()

        # Transactions fall after opening and within the recent window.
        recent_start = now64 - np.timedelta64(RECENT_WINDOW_DAYS, "D")
        window_start = np.maximum(openings, recent_start)
        max_days = ((now64 - window_start) / np.timedelta64(1, "D")).astype(np.int64)
        max_days = np.maximum(max_days, 1)
        offsets = rng.integers(0, max_days)
        trans = window_start + offsets.astype("timedelta64[D]")

        # Amounts.
        amount = np.round(rng.uniform(50, 3000, n), 2)

        # Injected dirty data for cleansing.
        null_mask = rng.random(n) < 0.02
        amount[null_mask] = np.nan
        nonpos_mask = rng.random(n) < 0.02
        amount[nonpos_mask] = -np.round(rng.uniform(0, 100, int(nonpos_mask.sum())), 2)

        early_mask = rng.random(n) < 0.02
        early_days = rng.integers(1, 365, n).astype("timedelta64[D]")
        trans = np.where(early_mask, openings - early_days, trans)

        biz = rng.choice(warehouse_df["biz_id"].to_numpy(), size=n)

        df = pd.DataFrame({
            "trans_date": pd.to_datetime(trans),
            "store_key": keys,
            "amount": amount,
            "biz_id": biz,
        })

        # Exact duplicates (about 3%).
        dup_count = max(1, int(n * 0.03))
        dup_idx = rng.choice(n, size=dup_count, replace=False)
        df = pd.concat([df, df.iloc[dup_idx]], ignore_index=True)
        df = df.iloc[rng.permutation(len(df))].reset_index(drop=True)
        return df[columns]
