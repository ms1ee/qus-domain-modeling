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
        for i in range(n):
            if i % 2 == 0:
                value_type = "High"
            elif i % 4 == 1:
                value_type = "Medium"
            else:
                value_type = "Low"

            # Deliberately leave some brand names empty (cleansing target).
            brand = None if i % 7 == 3 else BRAND_NAMES[i % len(BRAND_NAMES)]
            org_path = ORG_PATHS[i % len(ORG_PATHS)]
            domain = DOMAIN_TYPES[i % len(DOMAIN_TYPES)]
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

        today = pd.Timestamp.now().normalize()
        span = max(int((today - DATA_START).days), 1)

        pos = self.rng.integers(0, len(store_df), size=num_sales)
        offsets = self.rng.integers(0, span + 1, size=num_sales)
        amounts = np.round(self.rng.uniform(20.0, 2000.0, size=num_sales), 2)

        dates = DATA_START + pd.to_timedelta(offsets, unit="D")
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

        dup_idx = self.rng.choice(num_sales, size=k, replace=False)
        sales = pd.concat([sales, sales.iloc[dup_idx]], ignore_index=True)

        return sales[columns].reset_index(drop=True)
