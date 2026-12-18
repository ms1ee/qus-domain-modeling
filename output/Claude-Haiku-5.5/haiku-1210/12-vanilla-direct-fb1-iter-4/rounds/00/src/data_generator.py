"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = ["Luxe Atelier", "Aurora Jewels", "Maison Verde", "Nova Timepieces", "Crest & Co"]
    ORG_PATHS = [
        "Group/East/Shanghai",
        "Group/North/Beijing",
        "Group/South/Shenzhen",
        "Group/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    PRIVATE_DOMAIN_PROBS = [0.40, 0.35, 0.25]
    VALUE_TYPES = ["High Value", "Standard Value", "Low Value"]
    VALUE_TYPE_PROBS = [0.50, 0.30, 0.20]
    WAREHOUSES = [
        ("BG001", "wh-shanghai-01"),
        ("BG002", "wh-beijing-02"),
        ("BG003", "wh-shenzhen-03"),
        ("BG004", "wh-chengdu-04"),
    ]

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

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n):
        rng = self.rng
        today = pd.Timestamp(datetime.now().date())

        store_keys = np.arange(1, n + 1)
        store_ids = [f"S{k:05d}" for k in store_keys]

        brands = rng.choice(self.BRANDS, size=n).astype(object)
        brands[rng.random(n) < 0.05] = None  # some missing brand names

        org_paths = rng.choice(self.ORG_PATHS, size=n)
        private_domains = rng.choice(
            self.PRIVATE_DOMAIN_TYPES, size=n, p=self.PRIVATE_DOMAIN_PROBS
        )
        value_types = rng.choice(self.VALUE_TYPES, size=n, p=self.VALUE_TYPE_PROBS)

        # Guarantee at least a few stores match the High Value filter.
        value_types[0] = "High Value"
        private_domains[0] = "Headquarters Direct"
        if n >= 2:
            value_types[1] = "High Value"
            private_domains[1] = "Regional Focus"

        opening_offsets = rng.integers(400, 1500, size=n)
        opening_dates = today - pd.to_timedelta(opening_offsets, unit="D")

        return pd.DataFrame(
            {
                "store_key": store_keys,
                "store_id": store_ids,
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": private_domains,
                "a_value_type": value_types,
                "opening_date": pd.to_datetime(np.asarray(opening_dates)),
            }
        )

    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": [item[0] for item in self.WAREHOUSES],
                "git_repo": [item[1] for item in self.WAREHOUSES],
            }
        )

    def _generate_sales(self, store_df, num_sales):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        rng = self.rng
        today = np.datetime64(datetime.now().date(), "ns")
        biz_ids = [item[0] for item in self.WAREHOUSES]

        # Round-robin assignment so every store receives transactions.
        store_idx = np.arange(num_sales) % len(store_df)
        store_keys = store_df["store_key"].to_numpy()[store_idx]
        open_arr = pd.to_datetime(store_df["opening_date"]).to_numpy()[store_idx]

        span_days = ((today - open_arr) / np.timedelta64(1, "D")).astype(int)
        span_days = np.maximum(span_days, 1)
        offsets = (rng.random(num_sales) * span_days).astype(int)
        trans_dates = open_arr + offsets.astype("timedelta64[D]")

        # Outliers: transactions dated before the store opening date.
        before_open = rng.random(num_sales) < 0.03
        back_days = rng.integers(1, 60, size=int(before_open.sum()))
        trans_dates[before_open] = open_arr[before_open] - back_days.astype("timedelta64[D]")

        amounts = np.round(rng.uniform(50, 5000, size=num_sales), 2)
        # Outliers: zero or negative amounts.
        nonpositive = rng.random(num_sales) < 0.03
        amounts[nonpositive] = -np.round(rng.uniform(0, 100, size=int(nonpositive.sum())), 2)
        # Missing amounts.
        null_amount = rng.random(num_sales) < 0.04
        amounts[null_amount] = np.nan

        biz = rng.choice(biz_ids, size=num_sales)

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans_dates),
                "store_key": store_keys,
                "amount": amounts,
                "biz_id": biz,
            }
        )

        # Duplicate some records so the deduplication step has work to do.
        dup_count = max(1, int(0.05 * num_sales))
        dup_idx = rng.choice(num_sales, size=dup_count, replace=True)
        sales = pd.concat([sales, sales.iloc[dup_idx]], ignore_index=True)
        sales = sales.iloc[rng.permutation(len(sales))].reset_index(drop=True)
        return sales[columns]
