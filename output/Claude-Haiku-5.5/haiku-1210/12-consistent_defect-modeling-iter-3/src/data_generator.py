"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames that mimic the source tables described in the PRD:
    * store dimension table
    * sales detail table
    * warehouse information table
The generator intentionally injects a small amount of dirty data (null amounts,
non-positive amounts, pre-opening transactions and exact duplicates) so that the
cleansing logic of the data processor has something to remove.
"""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewelry",
    "Velvet Timepiece",
    "Maison Noir",
    "Crystal Bloom",
    None,  # empty brand names are filled with 'Unknown Brand' during cleansing
]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
VALUE_TYPES = ["High Value", "Medium Value", "Low Value"]
BIZ_WAREHOUSES = {
    "BIZ001": "wh-east-01",
    "BIZ002": "wh-north-02",
    "BIZ003": "wh-south-03",
    "BIZ004": "wh-west-04",
}


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 1:
            raise ValueError("num_sales must be at least 1")

        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(int(num_stores), today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(int(num_sales), store_df, warehouse_df, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, n, today):
        rng = self._rng
        keys = np.arange(1, n + 1)
        value_types = rng.choice(VALUE_TYPES, size=n, p=[0.5, 0.3, 0.2]).tolist()
        domains = rng.choice(
            PRIVATE_DOMAIN_TYPES, size=n, p=[0.4, 0.4, 0.2]
        ).tolist()
        brands = [BRAND_NAMES[int(i)] for i in rng.integers(0, len(BRAND_NAMES), size=n)]
        orgs = rng.choice(ORG_PATHS, size=n).tolist()
        days_back = rng.integers(900, 1400, size=n)

        # Guarantee at least one store that survives the High Value filter.
        value_types[0] = "High Value"
        domains[0] = "Headquarters Direct"

        df = pd.DataFrame(
            {
                "store_key": keys.astype(int),
                "store_id": [f"ST{int(k):05d}" for k in keys],
                "brand_name": brands,
                "org_path": orgs,
                "private_domain_type": domains,
                "a_value_type": value_types,
                "opening_date": [today - pd.Timedelta(days=int(d)) for d in days_back],
            }
        )
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    # --------------------------------------------------------------- warehouse
    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": list(BIZ_WAREHOUSES.keys()),
                "git_repo": list(BIZ_WAREHOUSES.values()),
            }
        )

    # ------------------------------------------------------------------ sales
    def _generate_sales(self, n, stores, warehouses, today):
        rng = self._rng
        biz_ids = warehouses["biz_id"].tolist()
        rows = []
        for _ in range(n):
            i = int(rng.integers(0, len(stores)))
            opening = stores["opening_date"].iloc[i]
            span = max((today - opening).days, 1)
            trans_date = opening + pd.Timedelta(days=int(rng.integers(0, span)))
            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": int(stores["store_key"].iloc[i]),
                    "biz_id": biz_ids[int(rng.integers(0, len(biz_ids)))],
                    "amount": round(float(rng.uniform(50, 5000)), 2),
                }
            )
        df = pd.DataFrame(rows, columns=["trans_date", "store_key", "biz_id", "amount"])

        k = max(1, n // 20)
        # Null amounts (removed by cleansing).
        null_idx = rng.choice(n, size=min(k, n), replace=False)
        df.loc[null_idx, "amount"] = np.nan
        # Non-positive amounts (removed by outlier filtering).
        neg_idx = rng.choice(n, size=min(k, n), replace=False)
        df.loc[neg_idx, "amount"] = -10.0
        # Transactions dated before the store opening date (removed by outlier filtering).
        early_idx = rng.choice(n, size=min(k, n), replace=False)
        open_map = dict(zip(stores["store_key"], stores["opening_date"]))
        early_dates = df.loc[early_idx, "store_key"].map(open_map)
        df.loc[early_idx, "trans_date"] = early_dates - pd.Timedelta(days=10)
        # Exact duplicates (removed by deduplication).
        dup = df.sample(n=min(k, n), random_state=int(rng.integers(0, 10**9)))
        df = pd.concat([df, dup], ignore_index=True)

        df = df.sample(frac=1.0, random_state=int(rng.integers(0, 10**9))).reset_index(drop=True)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["store_key"] = df["store_key"].astype(int)
        df["amount"] = df["amount"].astype(float)
        return df
