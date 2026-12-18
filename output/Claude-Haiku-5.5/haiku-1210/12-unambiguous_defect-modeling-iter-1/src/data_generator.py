"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames that mimic the source tables described in the PRD:
store dimension table, sales detail table and warehouse information table.
The generated data intentionally contains some dirty records (missing brand names,
NULL / non-positive amounts, transactions before opening, duplicates) so that the
cleansing logic of the data processor has something to work on.
"""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = ["Luxe Atelier", "Aurora Jewels", "Noble Timepiece", "Velvet Leather"]
PRIVATE_DOMAIN_TYPES = [
    "Member Store",
    "Mini Program Store",
    "Community Store",
    "Public Domain Store",
]
VALUE_TYPES = ["High Value", "Standard Value"]
REGIONS = ["North", "South", "East", "West"]
BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]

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
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 1:
            raise ValueError("num_sales must be at least 1")

        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ helpers
    def _today(self):
        return pd.Timestamp(datetime.now()).normalize()

    def _pick(self, seq):
        return seq[int(self.rng.integers(len(seq)))]

    # ------------------------------------------------------------- generators
    def _generate_stores(self, num_stores):
        now = self._today()
        rows = []
        for i in range(num_stores):
            store_key = f"SK{i + 1:05d}"
            store_id = f"S{i + 1:05d}"
            if i == 0:
                # Guarantee at least one qualifying high-value store.
                value_type = "High Value"
                private_type = "Member Store"
            else:
                value_type = "High Value" if self.rng.random() < 0.5 else "Standard Value"
                private_type = self._pick(PRIVATE_DOMAIN_TYPES)
            brand = None if self.rng.random() < 0.1 else self._pick(BRAND_NAMES)
            org_path = (
                f"{self._pick(REGIONS)}/City{int(self.rng.integers(1, 6))}"
                f"/District{int(self.rng.integers(1, 4))}"
            )
            opening = now - pd.Timedelta(days=int(self.rng.integers(365, 1500)))
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_type,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_sales(self, store_df, num_sales):
        now = self._today()
        store_keys = store_df["store_key"].tolist()
        openings = pd.to_datetime(store_df["opening_date"]).tolist()
        num_store_rows = len(store_keys)

        rows = []
        for j in range(num_sales):
            # The first pass assigns one transaction per store so every store has sales.
            idx = j if j < num_store_rows else int(self.rng.integers(num_store_rows))
            opening = openings[idx]
            span = max((now - opening).days, 1)
            trans = opening + pd.Timedelta(days=int(self.rng.integers(0, span)))
            amount = round(float(self.rng.uniform(20.0, 2000.0)), 2)
            biz_id = self._pick(BIZ_IDS)

            r = self.rng.random()
            if r < 0.04:
                amount = np.nan  # NULL amount
            elif r < 0.07:
                amount = -abs(amount) if amount else -1.0  # non-positive amount
            elif r < 0.10:
                trans = opening - pd.Timedelta(days=int(self.rng.integers(1, 30)))  # before opening

            rows.append(
                {
                    "trans_date": trans,
                    "store_key": store_keys[idx],
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

        sales_df = pd.DataFrame(rows, columns=SALES_COLUMNS)

        # Add some duplicated transaction records.
        dup_count = max(1, int(num_sales * 0.03))
        dup_idx = self.rng.integers(0, len(sales_df), size=dup_count)
        sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx]], ignore_index=True)

        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"]).dt.normalize()
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        perm = self.rng.permutation(len(sales_df))
        return sales_df.iloc[perm].reset_index(drop=True)

    def _generate_warehouses(self):
        rows = [
            {"biz_id": biz, "git_repo": f"wh-repo-{i + 1:02d}"}
            for i, biz in enumerate(BIZ_IDS)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)
