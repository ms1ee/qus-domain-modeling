"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames that mimic the store dimension table,
the sales detail table and the warehouse information table. The data
intentionally contains dirty records (missing amounts, non-positive amounts,
transactions before the store opening date, duplicate rows, missing brand
names) so that the cleansing logic of the processor is exercised.
"""

from datetime import datetime

import numpy as np
import pandas as pd

PRIVATE_DOMAIN_TYPES = [
    "Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "App",
    "Membership Only",
]
BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Velvet Timepiece",
    "Noble Leather",
    "Crystal Cosmetics",
    "Maison Silk",
]
REGIONS = ["East China", "North China", "South China", "West China"]
WAREHOUSE_COUNT = 5
HIGH_VALUE_SHARE = 0.4
MISSING_BRAND_SHARE = 0.1
DIRTY_SHARE = 0.03
DUPLICATE_SHARE = 0.02
PRISTINE_HEAD = 3  # first rows are kept clean so that store 0 always has data


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = np.datetime64(datetime.now().date())
        warehouse_df = self._generate_warehouses()
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Warehouse information table
    # ------------------------------------------------------------------ #
    def _generate_warehouses(self):
        biz_ids = [f"BIZ{i:03d}" for i in range(1, WAREHOUSE_COUNT + 1)]
        repos = [f"warehouse-repo-{i:02d}" for i in range(1, WAREHOUSE_COUNT + 1)]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": repos})

    # ------------------------------------------------------------------ #
    # Store dimension table
    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores, today):
        rng = self._rng
        idx = np.arange(num_stores)
        store_keys = [f"SK{i:06d}" for i in idx]
        store_ids = [f"S{i:06d}" for i in idx]

        brands = np.array(rng.choice(BRAND_NAMES, size=num_stores), dtype=object)
        missing_brand = rng.random(num_stores) < MISSING_BRAND_SHARE
        missing_brand[0] = False
        brands[missing_brand] = None

        regions = rng.choice(REGIONS, size=num_stores)
        cities = rng.integers(1, 6, size=num_stores)
        org_paths = [
            f"{region}/City-{city}/{sid}"
            for region, city, sid in zip(regions, cities, store_ids)
        ]

        private_types = [
            PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)] for i in idx
        ]

        is_high = rng.random(num_stores) < HIGH_VALUE_SHARE
        is_high[0] = True
        a_value_types = np.where(is_high, "High Value", "Standard Value")

        offsets_days = rng.integers(730, 2200, size=num_stores)
        opening = np.datetime64(today) - offsets_days.astype("timedelta64[D]")

        return pd.DataFrame(
            {
                "store_key": store_keys,
                "store_id": store_ids,
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": private_types,
                "a_value_type": a_value_types,
                "opening_date": pd.to_datetime(opening),
            }
        )

    # ------------------------------------------------------------------ #
    # Sales detail table
    # ------------------------------------------------------------------ #
    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        rng = self._rng
        if num_sales == 0:
            return pd.DataFrame(
                {
                    "trans_date": pd.Series(dtype="datetime64[ns]"),
                    "store_key": pd.Series(dtype=object),
                    "amount": pd.Series(dtype=float),
                    "biz_id": pd.Series(dtype=object),
                }
            )

        num_stores = len(store_df)
        store_idx = rng.integers(0, num_stores, size=num_sales)
        store_idx[: min(num_sales, PRISTINE_HEAD)] = 0

        openings = store_df["opening_date"].to_numpy(dtype="datetime64[ns]")[store_idx]
        latest = np.datetime64(today) - np.timedelta64(1, "D")
        span = ((latest - openings) / np.timedelta64(1, "D")).astype(float)
        span = np.maximum(np.floor(span), 1.0)
        day_offsets = np.floor(rng.random(num_sales) * span).astype(np.int64)
        trans_dates = openings + day_offsets.astype("timedelta64[D]")

        amounts = np.round(rng.lognormal(mean=6.0, sigma=0.6, size=num_sales), 2)
        warehouse_ids = warehouse_df["biz_id"].to_numpy()
        biz_ids = warehouse_ids[rng.integers(0, len(warehouse_ids), size=num_sales)]
        store_keys = store_df["store_key"].to_numpy()[store_idx]

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans_dates),
                "store_key": store_keys,
                "amount": amounts.astype(float),
                "biz_id": biz_ids,
            }
        )

        # Inject dirty records (never touching the pristine head rows).
        if num_sales > PRISTINE_HEAD:
            pool = np.arange(PRISTINE_HEAD, num_sales)
            n_dirty = min(len(pool), max(1, int(DIRTY_SHARE * len(pool))))

            nan_idx = rng.choice(pool, size=n_dirty, replace=False)
            sales.loc[nan_idx, "amount"] = np.nan

            nonpos_idx = rng.choice(pool, size=n_dirty, replace=False)
            sales.loc[nonpos_idx, "amount"] = -sales.loc[nonpos_idx, "amount"].to_numpy()

            early_idx = rng.choice(pool, size=n_dirty, replace=False)
            early_days = rng.integers(1, 30, size=len(early_idx)).astype("timedelta64[D]")
            sales.loc[early_idx, "trans_date"] = openings[early_idx] - early_days

            n_dup = max(1, int(DUPLICATE_SHARE * num_sales))
            dup_idx = rng.choice(pool, size=min(n_dup, len(pool)), replace=True)
            sales = pd.concat([sales, sales.iloc[dup_idx]], ignore_index=True)

        sales = sales.sample(
            frac=1.0, random_state=int(rng.integers(0, 2**31 - 1))
        ).reset_index(drop=True)
        return sales
