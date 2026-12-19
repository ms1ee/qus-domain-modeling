"""Simulated multi-source data generator for high-value store analytics."""

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Boutique",
    "Aurora Jewelry",
    "Velvet Watch",
    "Noble Leather",
    "Crystal Cosmetics",
]
REGIONS = ["North", "South", "East", "West"]
PRIVATE_DOMAIN_TYPES = [
    "Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "APP",
    "Community Group",
]
RELEVANT_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat", "APP"]
NON_RELEVANT_TYPE = "Community Group"
BIZ_IDS = [f"BIZ{i:02d}" for i in range(1, 6)]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)
        self.today = pd.Timestamp.now().normalize()

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n):
        rng = self.rng
        store_key = np.arange(1, n + 1)
        store_id = np.array([f"S{k:05d}" for k in store_key], dtype=object)

        brand = rng.choice(BRAND_NAMES, size=n).astype(object)
        brand[rng.random(n) < 0.05] = None  # missing brand names to be cleansed
        brand[0] = BRAND_NAMES[0]

        region = rng.choice(REGIONS, size=n)
        city = rng.integers(1, 6, size=n)
        mall = rng.integers(1, 20, size=n)
        org_path = np.array(
            [f"{r}/City{c}/Mall{m}" for r, c, m in zip(region, city, mall)],
            dtype=object,
        )

        is_high = rng.random(n) < 0.7
        is_high[0] = True
        relevant = rng.random(n) < 0.8
        relevant[0] = True
        relevant_pick = rng.choice(RELEVANT_TYPES, size=n)
        private_domain = np.where(relevant, relevant_pick, NON_RELEVANT_TYPE)
        a_value = np.where(is_high, "High Value", "Normal Value")

        opening_offsets = rng.integers(1000, 2500, size=n)
        opening = (self.today - pd.to_timedelta(opening_offsets, unit="D")).to_numpy()

        return pd.DataFrame(
            {
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_domain,
                "a_value_type": a_value,
                "opening_date": opening,
            }
        )

    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": BIZ_IDS,
                "git_repo": [f"warehouse-{i:02d}" for i in range(1, len(BIZ_IDS) + 1)],
            }
        )

    def _generate_sales(self, store_df, warehouse_df, n):
        rng = self.rng
        n_stores = len(store_df)
        idx = rng.integers(0, n_stores, size=n)
        idx[0] = 0  # guarantee at least one transaction for the first store

        keys = store_df["store_key"].to_numpy()
        sids = store_df["store_id"].to_numpy()
        openings = pd.to_datetime(store_df["opening_date"]).to_numpy()

        start = self.today - pd.Timedelta(days=730)
        offsets = rng.integers(0, 730, size=n)
        trans = (start + pd.to_timedelta(offsets, unit="D")).to_numpy()
        amount = np.round(rng.uniform(20, 3000, size=n), 2)
        biz = rng.choice(warehouse_df["biz_id"].to_numpy(), size=n)

        df = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans),
                "store_key": keys[idx],
                "store_id": sids[idx],
                "amount": amount,
                "biz_id": biz,
            }
        )

        k = max(1, n // 20)

        # Missing amounts (to be removed during cleansing)
        null_rows = rng.choice(n, size=k, replace=False)
        df.loc[null_rows, "amount"] = np.nan

        # Non-positive amounts (outliers)
        neg_rows = rng.choice(n, size=k, replace=False)
        df.loc[neg_rows, "amount"] = -df.loc[neg_rows, "amount"].abs()

        # Transactions dated before the store opening date (outliers)
        early_rows = rng.choice(n, size=k, replace=False)
        early_dates = (
            pd.to_datetime(openings[idx[early_rows]])
            - pd.to_timedelta(rng.integers(1, 30, size=k), unit="D")
        ).to_numpy()
        df.loc[early_rows, "trans_date"] = early_dates

        # Duplicate records sharing the composite key (biz_id, trans_date, store_id)
        dup_idx = rng.choice(n, size=k, replace=False)
        dup = df.iloc[dup_idx].copy()
        df = pd.concat([df, dup], ignore_index=True)

        df = df.sample(frac=1, random_state=int(rng.integers(0, 1_000_000_000)))
        return df.reset_index(drop=True)
