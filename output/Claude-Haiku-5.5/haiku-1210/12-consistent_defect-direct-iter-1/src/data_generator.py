"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import timedelta

import numpy as np
import pandas as pd

BRANDS = ["Aurora Jewelry", "Lumen Watches", "Velvet Atelier", "Crest Leather", "Nova Cosmetics"]
REGIONS = ["East", "West", "North", "South", "Central"]
CITIES = ["Shanghai", "Beijing", "Shenzhen", "Chengdu", "Hangzhou"]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
A_VALUE_TYPES = ["High Value", "Normal Value"]
BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
GIT_REPOS = ["wh-east-01", "wh-west-02", "wh-north-03", "wh-south-04", "wh-central-05"]

SALES_COLUMNS = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables.

    The generated data intentionally contains some dirty records (missing amounts,
    non-positive amounts, transactions before opening, duplicates) so that the
    cleansing logic of the DataProcessor is exercised.
    """

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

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

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, n):
        rng = self._rng
        today = pd.Timestamp.now().normalize()

        store_key = np.arange(1, n + 1)
        store_id = np.array([f"S{k:05d}" for k in store_key], dtype=object)

        brand = np.array([BRANDS[i] for i in rng.integers(0, len(BRANDS), n)], dtype=object)
        missing_brand = rng.random(n) < 0.1
        brand[missing_brand] = None

        region_idx = rng.integers(0, len(REGIONS), n)
        city_idx = rng.integers(0, len(CITIES), n)
        org_path = np.array(
            [f"{REGIONS[r]}/{CITIES[c]}/Store-{k:05d}" for r, c, k in zip(region_idx, city_idx, store_key)],
            dtype=object,
        )

        private_domain = np.array(
            [PRIVATE_DOMAIN_TYPES[i] for i in rng.integers(0, len(PRIVATE_DOMAIN_TYPES), n)],
            dtype=object,
        )
        a_value = np.array([A_VALUE_TYPES[i] for i in rng.integers(0, len(A_VALUE_TYPES), n)], dtype=object)

        # Guarantee at least one clearly qualifying high-value store.
        a_value[0] = "High Value"
        private_domain[0] = "Headquarters Direct"
        if n >= 2:
            a_value[1] = "High Value"
            private_domain[1] = "Regional Focus"

        opening_offset = rng.integers(400, 1000, n)
        opening_date = pd.to_datetime(today - pd.to_timedelta(opening_offset, unit="D"))

        return pd.DataFrame(
            {
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_domain,
                "a_value_type": a_value,
                "opening_date": np.asarray(opening_date),
            },
            columns=STORE_COLUMNS,
        )

    # --------------------------------------------------------------- warehouse
    def _generate_warehouses(self):
        return pd.DataFrame(
            {"biz_id": BIZ_IDS, "git_repo": GIT_REPOS},
            columns=WAREHOUSE_COLUMNS,
        )

    # ------------------------------------------------------------------- sales
    def _generate_sales(self, store_df, num_sales):
        rng = self._rng
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        today = pd.Timestamp.now().normalize()
        n = num_sales

        idx = rng.integers(0, len(store_df), n)
        # Guard rows: make sure the first sales belong to the first store and are clean,
        # so that the processed output is never empty for a non-trivial request.
        guard = min(n, 5)
        idx[:guard] = 0

        opening = pd.DatetimeIndex(pd.to_datetime(store_df["opening_date"]).to_numpy()[idx])
        span_days = np.asarray((today - opening).days)
        offset = np.floor(rng.random(n) * (span_days + 1)).astype(int)
        trans_date = opening + pd.to_timedelta(offset, unit="D")

        amount = np.round(rng.uniform(20.0, 2000.0, n), 2)
        biz_id = np.array([BIZ_IDS[i] for i in rng.integers(0, len(BIZ_IDS), n)], dtype=object)

        sales = pd.DataFrame(
            {
                "trans_date": np.asarray(trans_date),
                "store_key": store_df["store_key"].to_numpy()[idx],
                "store_id": store_df["store_id"].to_numpy()[idx],
                "amount": amount,
                "biz_id": biz_id,
            },
            columns=SALES_COLUMNS,
        )

        # Inject dirty records (never into the guard rows).
        draw = rng.random(n)
        draw[:guard] = 1.0
        null_mask = draw < 0.04
        neg_mask = (draw >= 0.04) & (draw < 0.07)
        early_mask = (draw >= 0.07) & (draw < 0.10)

        sales.loc[null_mask, "amount"] = np.nan
        sales.loc[neg_mask, "amount"] = -sales.loc[neg_mask, "amount"].abs()
        early_dates = np.asarray(opening - pd.Timedelta(days=30))
        sales.loc[early_mask, "trans_date"] = early_dates[early_mask]

        # Inject duplicates on the composite key (biz_id, trans_date, store_id).
        num_dup = int(n * 0.03)
        if num_dup > 0:
            dup_idx = rng.choice(n, size=num_dup, replace=False)
            duplicates = sales.iloc[dup_idx].copy()
            sales = pd.concat([sales, duplicates], ignore_index=True)

        order = rng.permutation(len(sales))
        sales = sales.iloc[order].reset_index(drop=True)
        return sales
