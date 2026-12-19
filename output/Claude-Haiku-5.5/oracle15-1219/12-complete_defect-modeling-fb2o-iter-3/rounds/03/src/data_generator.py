"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store_df     - store dimension table
  * sales_df     - sales detail table (contains some dirty records so that the
                   cleansing and deduplication logic has real work to do)
  * warehouse_df - warehouse / business group information table
"""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Watch",
    "Aurora Jewelry",
    "Velvet Leather",
    "Nova Cosmetics",
    "Crest Fashion",
]

PRIVATE_DOMAIN_TYPES = [
    "WeCom Group",
    "Mini Program",
    "Membership Community",
    "Official Account",
]

ORG_REGIONS = {
    "East China": ["Shanghai", "Hangzhou"],
    "South China": ["Shenzhen", "Guangzhou"],
    "North China": ["Beijing", "Tianjin"],
}

BUSINESS_GROUPS = ["BG01", "BG02", "BG03", "BG04"]

A_VALUE_TYPES = ["High Value", "Standard Value", "Low Value"]
A_VALUE_PROBS = [0.6, 0.25, 0.15]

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
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)
        self._today = pd.Timestamp(datetime.now().date())

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Store dimension table
    # ------------------------------------------------------------------
    def _generate_stores(self, num_stores):
        rng = self._rng
        rows = []
        for i in range(num_stores):
            region = str(rng.choice(list(ORG_REGIONS.keys())))
            city = str(rng.choice(ORG_REGIONS[region]))

            if i == 0:
                a_type = "High Value"  # guarantee at least one high-value store
            else:
                a_type = str(rng.choice(A_VALUE_TYPES, p=A_VALUE_PROBS))

            # ~10% of stores have a missing brand name
            brand = None if rng.random() < 0.1 else str(rng.choice(BRANDS))

            days_ago = int(rng.integers(365, 1096))
            opening = self._today - pd.Timedelta(days=days_ago)

            rows.append(
                {
                    "store_key": f"K{i + 1:06d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": f"{region}/{city}/Store-{i + 1:04d}",
                    "private_domain_type": str(rng.choice(PRIVATE_DOMAIN_TYPES)),
                    "a_value_type": a_type,
                    "opening_date": opening,
                }
            )

        store_df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    # ------------------------------------------------------------------
    # Warehouse information table
    # ------------------------------------------------------------------
    def _generate_warehouses(self):
        rows = [
            {
                "biz_id": biz,
                "git_repo": f"git@repo.retail.local:warehouse/{biz.lower()}.git",
            }
            for biz in BUSINESS_GROUPS
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    # ------------------------------------------------------------------
    # Sales detail table
    # ------------------------------------------------------------------
    def _generate_sales(self, store_df, num_sales):
        rng = self._rng
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        store_keys = store_df["store_key"].tolist()
        openings = pd.to_datetime(store_df["opening_date"]).tolist()
        open_map = dict(zip(store_keys, openings))

        records = []
        for i in range(num_sales):
            # row 0 always belongs to the first (high-value) store and is clean
            s_idx = 0 if i == 0 else int(rng.integers(0, len(store_keys)))
            open_d = openings[s_idx]
            span = max(1, (self._today - open_d).days)
            trans_date = open_d + pd.Timedelta(days=int(rng.integers(0, span + 1)))
            amount = round(float(rng.uniform(50, 3000)), 2)
            biz = str(rng.choice(BUSINESS_GROUPS))
            records.append([trans_date, store_keys[s_idx], amount, biz])

        # ---- inject dirty data -----------------------------------------
        n = len(records)
        if n > 1:
            k = max(1, int(round(n * 0.03)))
            perm = rng.permutation(np.arange(1, n))
            null_idx = perm[:k]
            neg_idx = perm[k:2 * k]
            early_idx = perm[2 * k:3 * k]

            for i in null_idx:
                records[i][2] = np.nan

            for i in neg_idx:
                if rng.random() < 0.5:
                    records[i][2] = -abs(float(records[i][2])) if not pd.isna(records[i][2]) else np.nan
                else:
                    records[i][2] = 0.0

            for i in early_idx:
                opening = open_map[records[i][1]]
                records[i][0] = opening - pd.Timedelta(days=int(rng.integers(1, 60)))

        # ---- inject duplicates (same biz_id + trans_date + store) -------
        dup_count = int(round(n * 0.05))
        if dup_count > 0:
            dup_idx = rng.choice(n, size=dup_count, replace=True)
            for j in dup_idx:
                records.append(list(records[j]))

        sales_df = pd.DataFrame(records, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce").astype(float)
        return sales_df
