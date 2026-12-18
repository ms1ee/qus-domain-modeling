"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
    - store dimension table
    - sales detail table (including deliberately dirty records for cleansing)
    - warehouse information table
"""

from datetime import date, timedelta

import numpy as np
import pandas as pd


BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewelry",
    "Maison Verre",
    "Velvet Timepiece",
    "Noble Leather",
    "Crystal Bloom",
]
REGIONS = ["East", "South", "North", "West"]
CITIES = ["Shanghai", "Beijing", "Shenzhen", "Chengdu", "Hangzhou"]
PRIVATE_DOMAIN_TYPES = ["WeChat Mini Program", "Official Account", "Mobile App", "Enterprise WeChat"]
OTHER_VALUE_TYPES = ["Normal Value", "Low Value"]
BIZ_IDS = ["BU01", "BU02", "BU03", "BU04", "BU05"]

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["store_key", "store_id", "trans_date", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    HIGH_VALUE_RATIO = 0.4
    HISTORY_DAYS = 730
    DIRTY_RATIO = 0.05

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) with exactly num_stores and num_sales rows."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        today = date.today()

        store_records = self._build_stores(num_stores, today)
        store_df = pd.DataFrame(store_records, columns=STORE_COLUMNS)
        sales_df = self._build_sales(store_records, num_sales, today)
        warehouse_df = pd.DataFrame(
            {
                "biz_id": BIZ_IDS,
                "git_repo": [f"https://git.example.com/warehouse/{b.lower()}.git" for b in BIZ_IDS],
            },
            columns=WAREHOUSE_COLUMNS,
        )
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _choice(self, options):
        return str(self._rng.choice(options))

    def _build_stores(self, num_stores, today):
        records = []
        for i in range(num_stores):
            is_high = i == 0 or self._rng.random() < self.HIGH_VALUE_RATIO
            a_value_type = "High Value" if is_high else self._choice(OTHER_VALUE_TYPES)
            brand = None if self._rng.random() < 0.1 else self._choice(BRAND_NAMES)
            org_path = f"{self._choice(REGIONS)}/{self._choice(CITIES)}/Mall-{i + 1:03d}"
            opening_offset = int(self._rng.integers(365 * 2, 365 * 6))
            records.append(
                {
                    "store_key": f"SK{i + 1:04d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": self._choice(PRIVATE_DOMAIN_TYPES),
                    "a_value_type": a_value_type,
                    "opening_date": today - timedelta(days=opening_offset),
                }
            )
        return records

    def _build_sales(self, stores, num_sales, today):
        store_open = {s["store_key"]: s["opening_date"] for s in stores}
        num_stores = len(stores)
        records = []

        for idx in range(num_sales):
            # Guarantee that every store receives at least one transaction when possible.
            pos = idx if idx < num_stores else int(self._rng.integers(0, num_stores))
            store = stores[pos]
            start = max(store["opening_date"], today - timedelta(days=self.HISTORY_DAYS))
            span = (today - start).days
            offset = int(self._rng.integers(0, span + 1)) if span > 0 else 0
            records.append(
                {
                    "store_key": store["store_key"],
                    "store_id": store["store_id"],
                    "trans_date": start + timedelta(days=offset),
                    "amount": round(float(self._rng.uniform(50.0, 5000.0)), 2),
                    "biz_id": self._choice(BIZ_IDS),
                }
            )

        n = len(records)
        if n > 0:
            # Inject dirty records in place so the total row count stays exactly num_sales.
            base = [dict(r) for r in records]
            k = max(1, int(n * self.DIRTY_RATIO))
            perm = self._rng.permutation(n)
            null_idx = perm[:k]
            neg_idx = perm[k:2 * k]
            pre_idx = perm[2 * k:3 * k]
            dup_idx = perm[3 * k:4 * k]

            for i in null_idx:
                records[int(i)]["amount"] = np.nan
            for i in neg_idx:
                records[int(i)]["amount"] = -round(float(self._rng.uniform(1.0, 500.0)), 2)
            for i in pre_idx:
                rec = records[int(i)]
                rec["trans_date"] = store_open[rec["store_key"]] - timedelta(
                    days=int(self._rng.integers(1, 60))
                )
            for i in dup_idx:
                src = int(self._rng.integers(0, n))
                records[int(i)] = dict(base[src])

        return pd.DataFrame(records, columns=SALES_COLUMNS)
