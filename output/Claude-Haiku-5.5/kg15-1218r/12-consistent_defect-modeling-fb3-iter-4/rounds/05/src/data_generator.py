"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
    * store_df     - store dimension table
    * sales_df     - sales detail table (contains some deliberately dirty rows:
                     NULL amounts, non-positive amounts, duplicates and
                     transactions dated before the store opening date)
    * warehouse_df - warehouse information table (biz_id -> git_repo)
"""

import numpy as np
import pandas as pd


BRAND_NAMES = [
    "Luxe Avenue",
    "Maison Prime",
    "Aurora Boutique",
    "Velvet Crown",
    "Golden Thread",
]

ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]

DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise Partner",
]

# Domain types used by high-value stores (these pass the filter).
HIGH_VALUE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
]

# Domain type used by non high-value stores.
NON_HIGH_VALUE_DOMAIN = "Franchise Partner"

WAREHOUSE_ROWS = [
    ("BIZ001", "wh-east-01"),
    ("BIZ002", "wh-north-02"),
    ("BIZ003", "wh-south-03"),
    ("BIZ004", "wh-west-04"),
]

DATA_START = pd.Timestamp("2019-01-01")


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be a non-negative integer")

        warehouse_df = self._generate_warehouses()
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Warehouse
    # ------------------------------------------------------------------
    def _generate_warehouses(self):
        return pd.DataFrame(WAREHOUSE_ROWS, columns=["biz_id", "git_repo"])

    # ------------------------------------------------------------------
    # Stores
    # ------------------------------------------------------------------
    def _generate_stores(self, n):
        rows = []
        high_count = 0
        for i in range(n):
            if i % 2 == 0:
                value_type = "High"
                domain = HIGH_VALUE_DOMAIN_TYPES[high_count % len(HIGH_VALUE_DOMAIN_TYPES)]
                high_count += 1
            else:
                value_type = "Medium" if i % 4 == 1 else "Low"
                domain = NON_HIGH_VALUE_DOMAIN

            # Deliberately leave some brand names empty (cleansing target).
            brand = None if i % 7 == 3 else BRAND_NAMES[i % len(BRAND_NAMES)]
            org_path = ORG_PATHS[i % len(ORG_PATHS)]
            opening = DATA_START + pd.Timedelta(days=int(self.rng.integers(0, 365)))

            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening.normalize(),
                }
            )
        return pd.DataFrame(rows)

    # ------------------------------------------------------------------
    # Sales
    # ------------------------------------------------------------------
    def _generate_sales(self, store_df, warehouse_df, num_sales):
        columns = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        n_stores = len(store_df)
        high_idx = np.flatnonzero(store_df["a_value_type"].to_numpy() == "High")
        all_idx = np.arange(n_stores)

        # Most sales go to high-value stores; a minority goes to other stores.
        use_high = (self.rng.random(num_sales) < 0.8) & (len(high_idx) > 0)
        pos = self.rng.choice(all_idx, size=num_sales)
        if len(high_idx) > 0:
            high_pick = self.rng.choice(high_idx, size=num_sales)
            pos = np.where(use_high, high_pick, pos)

        openings = pd.DatetimeIndex(pd.to_datetime(store_df["opening_date"]))
        open_arr = openings.to_numpy()[pos]
        open_index = pd.DatetimeIndex(open_arr)

        today = pd.Timestamp.now().normalize()
        days_avail = np.maximum(np.asarray((today - open_index).days, dtype=float), 1.0)
        offsets = np.floor(self.rng.random(num_sales) * days_avail).astype(int)
        dates = open_index + pd.to_timedelta(offsets, unit="D")

        amounts = np.round(self.rng.uniform(20.0, 2000.0, size=num_sales), 2)
        biz_values = warehouse_df["biz_id"].to_numpy()[pos % len(warehouse_df)]

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(dates),
                "store_key": store_df["store_key"].to_numpy()[pos],
                "store_id": store_df["store_id"].to_numpy()[pos],
                "amount": amounts.astype(float),
                "biz_id": biz_values,
            }
        )

        # Inject dirty records for the cleansing pipeline.
        k = min(max(1, int(num_sales * 0.03)), num_sales)

        null_idx = self.rng.choice(num_sales, size=k, replace=False)
        sales.loc[null_idx, "amount"] = np.nan

        remaining = np.setdiff1d(np.arange(num_sales), null_idx)
        if len(remaining) > 0:
            neg_k = min(k, len(remaining))
            neg_idx = self.rng.choice(remaining, size=neg_k, replace=False)
            half = neg_idx[: neg_k // 2]
            zero = neg_idx[neg_k // 2:]
            sales.loc[half, "amount"] = -np.abs(sales.loc[half, "amount"].to_numpy())
            sales.loc[zero, "amount"] = 0.0

        # Some transactions dated before the store opening date (outliers).
        pre_idx = self.rng.choice(num_sales, size=k, replace=False)
        pre_offsets = self.rng.integers(1, 30, size=k)
        sales.loc[pre_idx, "trans_date"] = (
            pd.DatetimeIndex(open_arr[pre_idx]) - pd.to_timedelta(pre_offsets, unit="D")
        )

        # Duplicate some rows (composite-key deduplication target).
        dup_idx = self.rng.choice(num_sales, size=k, replace=False)
        sales = pd.concat([sales, sales.iloc[dup_idx]], ignore_index=True)

        return sales[columns].reset_index(drop=True)
