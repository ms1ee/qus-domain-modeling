"""Simulated multi-source data generator for high-value store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    BRANDS = [
        "Luxora",
        "Aurelle",
        "Maison Kent",
        "Velour & Co",
        "Serene Atelier",
        "Noble Crest",
    ]
    ORG_PATHS = [
        "Greater China/East/Shanghai",
        "Greater China/North/Beijing",
        "Greater China/South/Shenzhen",
        "Asia Pacific/Japan/Tokyo",
        "Europe/UK/London",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    BIZ_WAREHOUSES = {
        "BIZ001": "wh-east-01",
        "BIZ002": "wh-north-02",
        "BIZ003": "wh-south-03",
        "BIZ004": "wh-apac-04",
    }
    HISTORY_DAYS = 730

    def __init__(self):
        self.rng = np.random.default_rng()

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = np.datetime64(datetime.now().date(), "D")
        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        idx = np.arange(num_stores)
        brands = [str(b) for b in self.rng.choice(self.BRANDS, size=num_stores)]
        # Simulate missing brand names (later filled with 'Unknown Brand').
        brand_values = [None if self.rng.random() < 0.1 else b for b in brands]
        org_paths = [self.ORG_PATHS[i % len(self.ORG_PATHS)] for i in idx]
        domains = [self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)] for i in idx]
        # Two of every three stores are high-value; store 0 is always high-value.
        a_values = ["High" if i % 3 != 2 else "Medium" for i in idx]
        offsets = self.rng.integers(400, 1500, size=num_stores)
        opening = today - offsets.astype("timedelta64[D]")

        return pd.DataFrame(
            {
                "store_key": (idx + 1).astype(int),
                "store_id": [f"S{i + 1:04d}" for i in idx],
                "brand_name": brand_values,
                "org_path": org_paths,
                "private_domain_type": domains,
                "a_value_type": a_values,
                "opening_date": pd.to_datetime(opening),
            }
        )

    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": list(self.BIZ_WAREHOUSES.keys()),
                "git_repo": list(self.BIZ_WAREHOUSES.values()),
            }
        )

    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        columns = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        num_stores = len(store_df)
        # Guarantee every store gets at least one transaction when possible.
        base = np.arange(min(num_sales, num_stores))
        extra = self.rng.integers(0, num_stores, size=num_sales - len(base))
        store_pos = np.concatenate([base, extra]).astype(int)
        self.rng.shuffle(store_pos)

        open_arr = store_df["opening_date"].values.astype("datetime64[D]")[store_pos]
        lower = today - np.timedelta64(self.HISTORY_DAYS, "D")
        start = np.maximum(open_arr, lower)
        span = (today - start).astype("timedelta64[D]").astype(int)
        offsets = np.floor(self.rng.random(num_sales) * (span + 1)).astype(int)
        trans = start + offsets.astype("timedelta64[D]")

        biz_ids = warehouse_df["biz_id"].values
        biz = biz_ids[self.rng.integers(0, len(biz_ids), size=num_sales)]
        amount = np.round(self.rng.uniform(50, 1500, size=num_sales), 2).astype(float)

        # Inject dirty records for the cleansing stage.
        mask_neg = self.rng.random(num_sales) < 0.02
        amount[mask_neg] = -np.abs(amount[mask_neg])
        mask_null = self.rng.random(num_sales) < 0.02
        amount[mask_null] = np.nan

        sales_df = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans),
                "store_key": store_df["store_key"].values[store_pos],
                "store_id": store_df["store_id"].values[store_pos],
                "amount": amount,
                "biz_id": biz,
            },
            columns=columns,
        )

        # Inject some duplicated records for the deduplication stage.
        dup_n = int(num_sales * 0.03)
        if dup_n > 0:
            dup_idx = self.rng.choice(num_sales, size=dup_n, replace=False)
            sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx]], ignore_index=True)

        return sales_df.reset_index(drop=True)
