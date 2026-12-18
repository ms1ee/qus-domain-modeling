"""Simulated multi-source data generator for high-value store operations analytics.

Produces three pandas DataFrames that mimic the store dimension table, the sales
detail table and the warehouse information table described in the PRD. The
generator also injects a controlled amount of dirty data (null amounts,
non-positive amounts, transactions before the store opening date and duplicate
records) so that the cleansing logic of the DataProcessor can be exercised.
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    BRAND_NAMES = [
        "Luxe Atelier",
        "Aurora Jewelry",
        "Maison Verre",
        "Velvet Timepiece",
        "Orchid Couture",
        "Noble Leather",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
        "HQ/Central/Wuhan",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "Membership App",
    ]
    VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
    VALUE_TYPE_PROBS = [0.5, 0.3, 0.2]
    REGIONS = ["EAST", "NORTH", "SOUTH", "WEST", "CENTRAL"]

    MAX_BIZ_GROUPS = 5
    MISSING_BRAND_RATE = 0.10
    NULL_AMOUNT_RATE = 0.03
    NON_POSITIVE_AMOUNT_RATE = 0.03
    EARLY_DATE_RATE = 0.03
    DUPLICATE_RATE = 0.03
    HIGH_VALUE_WEIGHT = 3.0
    MIN_OPENING_DAYS_AGO = 90
    MAX_OPENING_DAYS_AGO = 720

    def __init__(self, seed: int = 42) -> None:
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now()).normalize()
        store_df = self._generate_store_table(num_stores, today)
        warehouse_df = self._generate_warehouse_table(num_stores)
        sales_df = self._generate_sales_table(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Store dimension table
    # ------------------------------------------------------------------ #
    def _generate_store_table(self, num_stores: int, today: pd.Timestamp) -> pd.DataFrame:
        rng = self._rng
        n = num_stores

        brand = rng.choice(np.array(self.BRAND_NAMES, dtype=object), size=n).astype(object)
        brand[rng.random(n) < self.MISSING_BRAND_RATE] = None

        org_path = rng.choice(np.array(self.ORG_PATHS, dtype=object), size=n)
        private_domain = rng.choice(np.array(self.PRIVATE_DOMAIN_TYPES, dtype=object), size=n)

        value_type = rng.choice(
            np.array(self.VALUE_TYPES, dtype=object), size=n, p=self.VALUE_TYPE_PROBS
        ).astype(object)
        value_type[0] = "High Value"  # guarantee at least one high-value store

        offsets = rng.integers(self.MIN_OPENING_DAYS_AGO, self.MAX_OPENING_DAYS_AGO + 1, size=n)
        opening = (today - pd.to_timedelta(offsets, unit="D")).to_numpy(dtype="datetime64[ns]")

        return pd.DataFrame(
            {
                "store_key": [f"SK{i:05d}" for i in range(1, n + 1)],
                "store_id": [f"ST{i:04d}" for i in range(1, n + 1)],
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_domain,
                "a_value_type": value_type,
                "opening_date": opening,
            }
        )

    # ------------------------------------------------------------------ #
    # Warehouse information table
    # ------------------------------------------------------------------ #
    def _generate_warehouse_table(self, num_stores: int) -> pd.DataFrame:
        num_biz = max(2, min(self.MAX_BIZ_GROUPS, num_stores))
        biz_ids = [f"BIZ{i:03d}" for i in range(1, num_biz + 1)]
        repos = [
            f"wh-{self.REGIONS[i % len(self.REGIONS)]}-{i + 1:02d}" for i in range(num_biz)
        ]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": repos})

    # ------------------------------------------------------------------ #
    # Sales detail table
    # ------------------------------------------------------------------ #
    def _generate_sales_table(
        self,
        store_df: pd.DataFrame,
        warehouse_df: pd.DataFrame,
        num_sales: int,
        today: pd.Timestamp,
    ) -> pd.DataFrame:
        rng = self._rng
        n = num_sales
        n_store = len(store_df)

        weights = np.where(
            store_df["a_value_type"].to_numpy() == "High Value",
            self.HIGH_VALUE_WEIGHT,
            1.0,
        )
        probs = weights / weights.sum()
        store_idx = rng.choice(n_store, size=n, p=probs)
        biz_idx = rng.integers(0, len(warehouse_df), size=n)

        opening_np = store_df["opening_date"].to_numpy(dtype="datetime64[ns]")[store_idx]
        opening_s = pd.Series(opening_np)
        span = (today - opening_s).dt.days.to_numpy().clip(min=0)
        offset = np.floor(rng.random(n) * (span + 1)).astype(int)
        offset = np.minimum(offset, span)
        trans_np = (opening_s + pd.to_timedelta(offset, unit="D")).to_numpy(dtype="datetime64[ns]")

        amount = np.round(rng.uniform(50.0, 5000.0, n), 2).astype(float)

        # Injected dirty data for the cleansing stage.
        non_positive = rng.random(n) < self.NON_POSITIVE_AMOUNT_RATE
        amount[non_positive] = -np.round(rng.uniform(0.0, 100.0, int(non_positive.sum())), 2)
        null_amount = rng.random(n) < self.NULL_AMOUNT_RATE
        amount[null_amount] = np.nan

        early = rng.random(n) < self.EARLY_DATE_RATE
        trans_np[early] = opening_np[early] - np.timedelta64(15, "D")

        df = pd.DataFrame(
            {
                "trans_date": trans_np,
                "store_key": store_df["store_key"].to_numpy(dtype=object)[store_idx],
                "amount": amount,
                "biz_id": warehouse_df["biz_id"].to_numpy(dtype=object)[biz_idx],
            }
        )

        dup_count = int(round(n * self.DUPLICATE_RATE))
        if dup_count > 0 and len(df) > 0:
            dup_rows = df.iloc[rng.integers(0, len(df), dup_count)]
            df = pd.concat([df, dup_rows], ignore_index=True)

        if len(df) > 0:
            df = df.iloc[rng.permutation(len(df))]
        return df.reset_index(drop=True)
