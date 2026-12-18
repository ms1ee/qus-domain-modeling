"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = [
    "Aurora Atelier",
    "Maison Lumen",
    "Velvet Oak",
    "Orion Luxe",
    "Silver Crest",
    "Nordic Pearl",
]

DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Community Operation"]

BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]

WAREHOUSE_REPOS = ["wh-east-01", "wh-west-02", "wh-north-03", "wh-south-04", "wh-central-05"]

EPOCH = pd.Timestamp("1970-01-01")

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))

        today = pd.Timestamp(datetime.now().date())
        store_df, opening = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, opening, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n, today):
        idx = np.arange(n)
        store_key = idx + 1
        store_id = np.array([f"ST{k:05d}" for k in store_key], dtype=object)

        brand = self.rng.choice(BRANDS, size=n).astype(object)
        null_mask = self.rng.random(n) < 0.10
        brand[null_mask] = None

        org_path = np.array(
            [
                f"Region{(i % 4) + 1:02d}/City{(i % 7) + 1:02d}/Store{k:05d}"
                for i, k in zip(idx, store_key)
            ],
            dtype=object,
        )

        domain = np.array([DOMAIN_TYPES[i % len(DOMAIN_TYPES)] for i in idx], dtype=object)
        value_type = np.where(self.rng.random(n) < 0.6, "High Value", "Standard Value").astype(object)

        # Guarantee at least one qualifying high-value store for a non-empty pipeline.
        value_type[0] = "High Value"
        domain[0] = "Headquarters Direct"
        if n > 1:
            value_type[1] = "High Value"
            domain[1] = "Regional Focus"

        opening_offset = self.rng.integers(400, 2000, size=n)
        opening = pd.DatetimeIndex(today - pd.to_timedelta(opening_offset, unit="D"))

        store_df = pd.DataFrame(
            {
                "store_key": store_key.astype(np.int64),
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": domain,
                "a_value_type": value_type,
                "opening_date": opening,
            },
            columns=STORE_COLUMNS,
        )
        return store_df, opening

    def _generate_warehouses(self):
        return pd.DataFrame(
            {"biz_id": BIZ_IDS, "git_repo": WAREHOUSE_REPOS[: len(BIZ_IDS)]},
            columns=WAREHOUSE_COLUMNS,
        )

    def _generate_sales(self, store_df, opening, num_sales, today):
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        n_stores = len(store_df)
        store_keys = store_df["store_key"].to_numpy(dtype=np.int64)
        chosen = self.rng.integers(0, n_stores, size=num_sales)

        open_days = np.asarray((opening - EPOCH).days, dtype=np.int64)
        today_days = int((today - EPOCH).days)
        lower = np.maximum(open_days[chosen], today_days - 730)
        span = today_days - lower
        offset = np.floor(self.rng.random(num_sales) * (span + 1)).astype(np.int64)
        trans_days = lower + offset
        trans_date = pd.to_datetime(trans_days, unit="D")

        amount = np.round(self.rng.uniform(50.0, 3000.0, size=num_sales), 2)
        biz = self.rng.choice(BIZ_IDS, size=num_sales)

        sales = pd.DataFrame(
            {
                "trans_date": pd.DatetimeIndex(trans_date),
                "store_key": store_keys[chosen],
                "amount": amount.astype(float),
                "biz_id": biz,
            },
            columns=SALES_COLUMNS,
        )

        # Inject dirty records for the cleansing stage.
        n_dirty = max(1, int(0.03 * num_sales))

        null_idx = self.rng.choice(num_sales, size=min(n_dirty, num_sales), replace=False)
        sales.loc[null_idx, "amount"] = np.nan

        neg_idx = self.rng.choice(num_sales, size=min(n_dirty, num_sales), replace=False)
        sales.loc[neg_idx, "amount"] = -np.abs(sales.loc[neg_idx, "amount"].fillna(100.0))

        early_idx = self.rng.choice(num_sales, size=min(n_dirty, num_sales), replace=False)
        open_map = pd.Series(opening, index=store_keys)
        sales.loc[early_idx, "trans_date"] = (
            sales.loc[early_idx, "store_key"].map(open_map).values - pd.Timedelta(days=30)
        )

        n_dup = max(1, int(0.03 * num_sales))
        dup = sales.sample(n=min(n_dup, len(sales)), random_state=7)
        sales = pd.concat([sales, dup], ignore_index=True)
        sales = sales.sample(frac=1.0, random_state=11).reset_index(drop=True)
        return sales[SALES_COLUMNS]
