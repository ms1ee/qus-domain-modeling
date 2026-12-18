"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames that mimic the source tables described in the PRD:
store dimension table, sales detail table and warehouse information table.
Some deliberately dirty records (missing brand names, NULL / non-positive amounts,
transactions before the store opening date, duplicated rows) are injected so that
the cleansing logic of the data processor has real work to do.
"""

from __future__ import annotations

from typing import Optional, Tuple

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewelry",
        "Maison Verde",
        "Nordic Timepiece",
        "Velvet Crown",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    DOMAIN_TYPES = [
        "WeChat Mini Program",
        "Official Account",
        "CRM Membership",
        "E-commerce Mall",
    ]
    OPENING_DAYS_BACK = 720
    SALES_DAYS_BACK = 365

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = np.random.default_rng(seed)

    def generate_all_data(
        self, num_stores: int, num_sales: int
    ) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        today = pd.Timestamp.now().normalize()

        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses(num_stores)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, num_stores: int, today: pd.Timestamp) -> pd.DataFrame:
        keys = np.arange(1, num_stores + 1)
        brands = [self.BRANDS[self._rng.integers(len(self.BRANDS))] for _ in range(num_stores)]
        for i in range(num_stores):
            # Simulate missing brand information in the dimension table.
            if i % 7 == 6:
                brands[i] = None
        org_paths = [self.ORG_PATHS[self._rng.integers(len(self.ORG_PATHS))] for _ in range(num_stores)]
        domains = [self.DOMAIN_TYPES[self._rng.integers(len(self.DOMAIN_TYPES))] for _ in range(num_stores)]
        value_types = [
            "High Value" if i % 2 == 0 else ("Standard" if i % 3 else "Economy")
            for i in range(num_stores)
        ]
        opening = today - pd.Timedelta(days=self.OPENING_DAYS_BACK)

        return pd.DataFrame(
            {
                "store_key": keys,
                "store_id": [f"S{k:05d}" for k in keys],
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": domains,
                "a_value_type": value_types,
                "opening_date": np.repeat(np.datetime64(opening.to_datetime64()), num_stores),
            }
        )

    # -------------------------------------------------------------- warehouses
    def _generate_warehouses(self, num_stores: int) -> pd.DataFrame:
        num_biz = max(1, min(5, num_stores))
        biz_ids = [f"BIZ{i:03d}" for i in range(1, num_biz + 1)]
        codes = [f"WH-{i:03d}" for i in range(1, num_biz + 1)]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": codes})

    # ------------------------------------------------------------------ sales
    def _generate_sales(
        self, store_df: pd.DataFrame, warehouse_df: pd.DataFrame, num_sales: int
    ) -> pd.DataFrame:
        cols = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
        if num_sales == 0 or store_df.empty or warehouse_df.empty:
            return pd.DataFrame(columns=cols)

        today = pd.Timestamp.now().normalize()
        store_keys = store_df["store_key"].to_numpy()
        biz_ids = warehouse_df["biz_id"].to_numpy()
        openings = store_df.set_index("store_key")["opening_date"]
        id_map = store_df.set_index("store_key")["store_id"]

        key_choice = self._rng.choice(store_keys, size=num_sales)
        biz_choice = self._rng.choice(biz_ids, size=num_sales)
        days_back = self._rng.integers(0, self.SALES_DAYS_BACK, size=num_sales)
        trans_dates = pd.to_datetime(
            np.asarray(today.to_datetime64() - days_back.astype("timedelta64[D]"), dtype="datetime64[ns]")
        )
        amounts = np.round(self._rng.uniform(50.0, 3000.0, size=num_sales), 2)

        sales = pd.DataFrame(
            {
                "trans_date": trans_dates,
                "store_key": key_choice,
                "store_id": pd.Series(key_choice).map(id_map).to_numpy(),
                "amount": amounts.astype(float),
                "biz_id": biz_choice,
            }
        )

        # ---- inject dirty records for the cleansing step ----
        n = len(sales)
        perm = self._rng.permutation(n)
        n_null = max(1, n // 25)
        n_nonpos = max(1, n // 25)
        null_idx = perm[:n_null]
        nonpos_idx = perm[n_null:n_null + n_nonpos]
        outlier_idx = perm[-max(1, n // 50):]

        sales.loc[null_idx, "amount"] = np.nan
        sales.loc[nonpos_idx, "amount"] = -5.0

        # Transactions dated before the store opening date.
        before_open = sales.loc[outlier_idx, "store_key"].map(openings)
        sales.loc[outlier_idx, "trans_date"] = pd.to_datetime(before_open.to_numpy()) - pd.Timedelta(days=30)

        # Duplicated rows (same biz_id + trans_date + store).
        dup_count = min(5, n)
        duplicates = sales.iloc[:dup_count].copy()
        sales = pd.concat([sales, duplicates], ignore_index=True)

        sales = sales.iloc[self._rng.permutation(len(sales))].reset_index(drop=True)
        return sales[cols]
