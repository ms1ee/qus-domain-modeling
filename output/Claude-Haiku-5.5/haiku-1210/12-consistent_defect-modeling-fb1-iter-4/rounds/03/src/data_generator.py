"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames:
  * store dimension table
  * sales detail table (with intentionally injected dirty records so that the
    cleansing logic has something to remove)
  * warehouse information table
"""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewelry",
    "Velvet Timepiece",
    "Noble Cosmetics",
    "Crest Leather",
    "Lumina Optics",
]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/East/Hangzhou",
    "HQ/South/Shenzhen",
    "HQ/North/Beijing",
    "HQ/West/Chengdu",
]
BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004"]
GIT_REPOS = ["wh-east-01", "wh-south-02", "wh-north-03", "wh-west-04"]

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

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)

        warehouse_df = self._generate_warehouse()
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _choice(self, options):
        return options[int(self.rng.integers(len(options)))]

    def _generate_warehouse(self):
        return pd.DataFrame(
            {"biz_id": BIZ_IDS, "git_repo": GIT_REPOS},
            columns=WAREHOUSE_COLUMNS,
        )

    def _generate_stores(self, num_stores):
        records = []
        for i in range(num_stores):
            store_key = i + 1
            if i == 0:
                # Guarantee at least one qualifying high-value store.
                a_value = "High"
                private_type = "Headquarters Direct"
            else:
                a_value = "High" if i % 3 != 2 else "Low"
                private_type = self._choice(PRIVATE_DOMAIN_TYPES)

            brand = None if self.rng.random() < 0.1 else self._choice(BRAND_NAMES)
            opening = datetime(2018, 1, 1) + timedelta(days=int(self.rng.integers(0, 1825)))

            records.append(
                {
                    "store_key": store_key,
                    "store_id": f"S{store_key:05d}",
                    "brand_name": brand,
                    "org_path": self._choice(ORG_PATHS),
                    "private_domain_type": private_type,
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(records, columns=STORE_COLUMNS)

    def _generate_sales(self, store_df, num_sales):
        if num_sales == 0 or store_df.empty:
            return pd.DataFrame(columns=SALES_COLUMNS)

        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        base_start = datetime(2023, 1, 1)
        openings = dict(zip(store_df["store_key"], store_df["opening_date"]))
        store_keys = list(store_df["store_key"])

        rows = []
        for _ in range(num_sales):
            store_key = store_keys[int(self.rng.integers(len(store_keys)))]
            opening = openings[store_key]
            start = max(opening.to_pydatetime() if hasattr(opening, "to_pydatetime") else opening,
                        base_start)
            span = max((today - start).days, 1)
            trans_date = start + timedelta(days=int(self.rng.integers(0, span)))
            amount = round(float(self.rng.lognormal(mean=6.5, sigma=0.8)), 2)
            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store_key,
                    "amount": amount,
                    "biz_id": self._choice(BIZ_IDS),
                }
            )

        # Inject dirty records (never touching the first few rows so that
        # some valid data always survives cleansing).
        if len(rows) > 5:
            pool = list(range(5, len(rows)))
            n_dirty = max(1, int(0.05 * len(rows)))
            for j in range(n_dirty):
                idx = pool[int(self.rng.integers(len(pool)))]
                kind = j % 3
                if kind == 0:
                    rows[idx]["amount"] = None  # NULL amount
                elif kind == 1:
                    rows[idx]["amount"] = -abs(rows[idx]["amount"])  # non-positive
                else:
                    opening = openings[rows[idx]["store_key"]]
                    opening = opening.to_pydatetime() if hasattr(opening, "to_pydatetime") else opening
                    rows[idx]["trans_date"] = opening - timedelta(days=int(self.rng.integers(1, 30)))

            # Inject duplicates of existing records (same biz_id + trans_date + store).
            n_dup = max(1, int(0.03 * len(rows)))
            for _ in range(n_dup):
                src = rows[int(self.rng.integers(len(rows)))]
                rows.append(dict(src))

        order = self.rng.permutation(len(rows))
        rows = [rows[int(k)] for k in order]
        return pd.DataFrame(rows, columns=SALES_COLUMNS)
