"""Simulated multi-source data generator for high-value retail store analytics.

Generates three tables as pandas DataFrames:
  * store dimension table  (store_key, store_id, brand_name, org_path,
                            private_domain_type, a_value_type, opening_date)
  * sales detail table     (trans_date, store_key, amount, biz_id)
  * warehouse table        (biz_id, git_repo)

The generator also injects a small amount of dirty data (missing amounts,
negative amounts, duplicated rows, transactions before the opening date,
missing brand names) so that the cleansing logic of the processor is exercised.
The number of rows in each table is exactly the requested count.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    BRANDS: List[str] = [
        "Aurora Luxe",
        "Maison Verde",
        "Lumen and Co",
        "Crest Atelier",
        "Velvet Row",
        "Nova Premier",
    ]
    REGIONS: Dict[str, List[str]] = {
        "North": ["Beijing", "Tianjin"],
        "South": ["Shenzhen", "Guangzhou"],
        "East": ["Shanghai", "Hangzhou"],
        "West": ["Chengdu", "Xian"],
    }
    A_VALUE_TYPES: List[str] = ["High", "Medium", "Low"]
    A_VALUE_PROBS: List[float] = [0.5, 0.3, 0.2]
    PRIVATE_DOMAIN_TYPES: List[str] = ["Headquarters Direct", "Regional Focus", "Franchise"]
    PRIVATE_DOMAIN_PROBS: List[float] = [0.4, 0.35, 0.25]

    HISTORY_DAYS = 730            # sales are generated within the last two years
    MIN_OPENING_AGE_DAYS = 900    # stores were opened before the sales history
    MAX_OPENING_AGE_DAYS = 2000
    AMOUNT_MIN = 100.0
    AMOUNT_MAX = 3000.0
    CLEAN_HEAD_ROWS = 5           # first rows are clean rows of the first store

    def __init__(self, seed: int = 42):
        self.rng = np.random.default_rng(seed)

    # ------------------------------------------------------------------ #
    # public API
    # ------------------------------------------------------------------ #
    def generate_all_data(self, num_stores, num_sales) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_stores(num_stores)
        num_biz = max(3, num_stores // 3)
        warehouse_df = self._generate_warehouses(num_biz)
        sales_df = self._generate_sales(num_sales, store_df, num_biz)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # helpers
    # ------------------------------------------------------------------ #
    def _generate_stores(self, n: int) -> pd.DataFrame:
        rng = self.rng
        now = pd.Timestamp.now().normalize()

        store_key = np.arange(1, n + 1, dtype=int)
        store_id = [f"S{k:04d}" for k in store_key]

        brand_idx = rng.integers(0, len(self.BRANDS), n)
        missing_brand = rng.random(n) < 0.10
        brand_name = [
            None if missing_brand[i] else self.BRANDS[int(brand_idx[i])] for i in range(n)
        ]

        region_names = list(self.REGIONS.keys())
        org_path = []
        for i in range(n):
            region = region_names[int(rng.integers(0, len(region_names)))]
            cities = self.REGIONS[region]
            city = cities[int(rng.integers(0, len(cities)))]
            org_path.append(f"HQ/{region}/{city}/{store_id[i]}")

        private_domain = [
            str(v) for v in rng.choice(self.PRIVATE_DOMAIN_TYPES, size=n, p=self.PRIVATE_DOMAIN_PROBS)
        ]
        a_value = [str(v) for v in rng.choice(self.A_VALUE_TYPES, size=n, p=self.A_VALUE_PROBS)]

        opening_days = rng.integers(self.MIN_OPENING_AGE_DAYS, self.MAX_OPENING_AGE_DAYS, n)
        opening_date = [now - pd.Timedelta(days=int(d)) for d in opening_days]

        # Guarantee at least one qualifying high-value store.
        a_value[0] = "High"
        private_domain[0] = "Headquarters Direct"
        brand_name[0] = self.BRANDS[0]

        return pd.DataFrame(
            {
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand_name,
                "org_path": org_path,
                "private_domain_type": private_domain,
                "a_value_type": a_value,
                "opening_date": pd.to_datetime(opening_date),
            }
        )

    def _generate_warehouses(self, num_biz: int) -> pd.DataFrame:
        biz_ids = np.arange(1, num_biz + 1, dtype=int)
        return pd.DataFrame(
            {
                "biz_id": biz_ids,
                "git_repo": [f"WH{b:03d}" for b in biz_ids],
            }
        )

    def _generate_sales(self, n: int, store_df: pd.DataFrame, num_biz: int) -> pd.DataFrame:
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if n == 0:
            return pd.DataFrame(
                {
                    "trans_date": pd.Series(dtype="datetime64[ns]"),
                    "store_key": pd.Series(dtype="int64"),
                    "amount": pd.Series(dtype="float64"),
                    "biz_id": pd.Series(dtype="int64"),
                }
            )

        rng = self.rng
        now = pd.Timestamp.now().normalize()
        keys = store_df["store_key"].to_numpy()
        open_map = dict(zip(store_df["store_key"].tolist(), store_df["opening_date"].tolist()))

        sk = rng.choice(keys, size=n).astype(int)
        head = min(self.CLEAN_HEAD_ROWS, n)
        sk[:head] = int(keys[0])  # keep some clean sales for the first (qualifying) store

        days = rng.integers(0, self.HISTORY_DAYS, n)
        minutes = rng.integers(0, 1440, n)
        trans = (
            now
            - pd.to_timedelta(days, unit="D")
            + pd.to_timedelta(minutes, unit="m")
        )
        amounts = np.round(rng.uniform(self.AMOUNT_MIN, self.AMOUNT_MAX, n), 2)
        biz = rng.integers(1, num_biz + 1, n).astype(int)

        df = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(np.asarray(trans)),
                "store_key": sk,
                "amount": amounts.astype(float),
                "biz_id": biz,
            }
        )

        pool = np.arange(head, n, dtype=int)

        def _pick(candidates: np.ndarray, frac: float) -> np.ndarray:
            if len(candidates) == 0:
                return np.array([], dtype=int)
            k = min(len(candidates), max(1, int(round(frac * n))))
            return np.asarray(rng.choice(candidates, size=k, replace=False), dtype=int)

        null_idx = _pick(pool, 0.03)
        neg_idx = _pick(np.setdiff1d(pool, null_idx), 0.02)
        early_idx = _pick(np.setdiff1d(pool, np.concatenate([null_idx, neg_idx])), 0.02)

        # Missing amounts (NULL)
        df.loc[null_idx, "amount"] = np.nan
        # Non-positive amounts
        df.loc[neg_idx, "amount"] = -df.loc[neg_idx, "amount"].abs()
        # Transactions dated before the store opening date
        for idx in early_idx:
            store_k = int(df.at[idx, "store_key"])
            df.at[idx, "trans_date"] = pd.Timestamp(open_map[store_k]) - pd.Timedelta(days=30)

        # Duplicated transactions (same biz_id + trans_date + store). Clean rows are
        # overwritten with copies of other clean rows so the total row count stays n.
        dup_pool = np.setdiff1d(pool, np.concatenate([null_idx, neg_idx, early_idx]))
        dst = _pick(dup_pool, 0.03)
        if len(dst) > 0:
            src_pool = np.setdiff1d(dup_pool, dst)
            if len(src_pool) > 0:
                src = np.asarray(rng.choice(src_pool, size=len(dst), replace=True), dtype=int)
                cols = ["trans_date", "store_key", "amount", "biz_id"]
                df.loc[dst, cols] = df.loc[src, cols].to_numpy()

        perm = rng.permutation(len(df))
        df = df.iloc[perm].reset_index(drop=True)
        return df[columns]
