"""Simulated multi-source data generator for high-value store analytics."""
from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = ["Luxe Atelier", "Maison Aurora", "Crown Gem", "Velvet Line", "Noble Craft"]
    PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat", "App"]
    VALUE_TYPES = ["Normal Value", "Low Value"]
    NUM_BUSINESS_GROUPS = 4

    # Injected data-quality issues (used to exercise the cleansing logic)
    OUTLIER_RATIO = 0.05        # amount <= 0
    NULL_RATIO = 0.03           # amount NULL
    PRE_OPENING_RATIO = 0.03    # trans_date earlier than opening_date
    DUPLICATE_RATIO = 0.03      # duplicate biz_id + trans_date + store (overwrites existing rows)

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_store_table(num_stores)
        warehouse_df = self._generate_warehouse_table()
        sales_df = self._generate_sales_table(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Store dimension table
    # ------------------------------------------------------------------ #
    def _generate_store_table(self, n):
        rng = self.rng
        store_key = np.arange(1, n + 1)
        store_id = np.array([f"S{k:05d}" for k in store_key], dtype=object)

        # Some brand names are intentionally blank / NULL
        brand_pool = self.BRANDS + [None, ""]
        brand_idx = rng.integers(0, len(brand_pool), n)
        brand_name = np.array([brand_pool[i] for i in brand_idx], dtype=object)

        region = rng.integers(1, 5, n)
        city = rng.integers(1, 10, n)
        mall = rng.integers(1, 30, n)
        org_path = np.array(
            [f"Region{r}/City{c}/Mall{m}" for r, c, m in zip(region, city, mall)],
            dtype=object,
        )

        pdt_idx = rng.integers(0, len(self.PRIVATE_DOMAIN_TYPES), n)
        private_domain_type = np.array(
            [self.PRIVATE_DOMAIN_TYPES[i] for i in pdt_idx], dtype=object
        )

        is_high = rng.random(n) < 0.5
        is_high[0] = True  # guarantee at least one high-value store
        other = np.where(rng.random(n) < 0.5, self.VALUE_TYPES[0], self.VALUE_TYPES[1])
        a_value_type = np.where(is_high, "High Value", other).astype(object)

        opening_offsets = rng.integers(0, 1000, n)
        opening_date = (
            np.datetime64("2019-01-01") + opening_offsets.astype("timedelta64[D]")
        ).astype("datetime64[ns]")

        return pd.DataFrame(
            {
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand_name,
                "org_path": org_path,
                "private_domain_type": private_domain_type,
                "a_value_type": a_value_type,
                "opening_date": opening_date,
            }
        )

    # ------------------------------------------------------------------ #
    # Warehouse information table
    # ------------------------------------------------------------------ #
    def _generate_warehouse_table(self):
        biz_ids = np.arange(1, self.NUM_BUSINESS_GROUPS + 1)
        git_repo = np.array([f"WH-{b:03d}" for b in biz_ids], dtype=object)
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": git_repo})

    # ------------------------------------------------------------------ #
    # Sales detail table
    # ------------------------------------------------------------------ #
    def _generate_sales_table(self, store_df, warehouse_df, num_sales):
        rng = self.rng
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        m = num_sales
        n_stores = len(store_df)
        today = pd.Timestamp(datetime.now().date())
        end_day = today - pd.Timedelta(days=1)
        window_start = today - pd.DateOffset(months=24)

        open_days = store_df["opening_date"].to_numpy().astype("datetime64[D]")
        win = np.datetime64(window_start.date(), "D")
        end = np.datetime64(end_day.date(), "D")
        start_days = np.minimum(np.maximum(open_days, win), end)
        span = (end - start_days).astype(int)

        # Round-robin store assignment (shuffled) so every store receives sales
        pos = rng.permutation(np.arange(m) % n_stores)
        offsets = np.floor(rng.random(m) * (span[pos] + 1)).astype(int)
        trans_days = start_days[pos] + offsets.astype("timedelta64[D]")
        amount = np.round(rng.uniform(50, 3000, m), 2).astype(float)
        biz = rng.choice(warehouse_df["biz_id"].to_numpy(), m)

        def pick(ratio):
            k = int(round(m * ratio))
            if k <= 0:
                return np.array([], dtype=int)
            return rng.choice(m, size=k, replace=False)

        # Outlier: amount <= 0
        idx = pick(self.OUTLIER_RATIO)
        half = len(idx) // 2
        amount[idx[:half]] = 0.0
        if len(idx) - half > 0:
            amount[idx[half:]] = -rng.uniform(1, 500, len(idx) - half)

        # Missing value: amount NULL
        idx = pick(self.NULL_RATIO)
        amount[idx] = np.nan

        # Outlier: transaction before store opening date
        idx = pick(self.PRE_OPENING_RATIO)
        if len(idx) > 0:
            back = rng.integers(1, 31, len(idx)).astype("timedelta64[D]")
            trans_days[idx] = open_days[pos[idx]] - back

        # Duplicates: overwrite some rows with the biz_id/trans_date/store key of
        # another row, so the total row count stays exactly num_sales
        if m >= 2:
            k = min(int(round(m * self.DUPLICATE_RATIO)), m - 1)
            if k > 0:
                dst = rng.choice(m, size=k, replace=False)
                others = np.setdiff1d(np.arange(m), dst)
                src = rng.choice(others, size=k, replace=True)
                pos[dst] = pos[src]
                trans_days[dst] = trans_days[src]
                biz[dst] = biz[src]

        store_key = store_df["store_key"].to_numpy()[pos]

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans_days),
                "store_key": store_key,
                "amount": amount,
                "biz_id": biz,
            }
        )
        sales = sales.iloc[rng.permutation(m)].reset_index(drop=True)
        return sales[columns]
