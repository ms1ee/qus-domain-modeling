"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames:
  * store dimension table
  * sales detail table (includes a few deliberately dirty rows so that the
    cleansing logic has something to do)
  * warehouse information table
"""

import numpy as np
import pandas as pd

PRIVATE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise",
    "Online Partner",
]
ALLOWED_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Velvet Timepiece",
    "Noble Leather",
    "Crystal Boutique",
]
ORG_PATHS = [
    "Group/East/Shanghai",
    "Group/West/Chengdu",
    "Group/North/Beijing",
    "Group/South/Shenzhen",
]
BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
GIT_REPOS = ["wh-east-01", "wh-west-02", "wh-north-03", "wh-south-04", "wh-central-05"]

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
        """Return (store_df, sales_df, warehouse_df).

        Stores with even index are high-value ('High') and alternate between
        the two allowed private domain types, so at least one store always
        survives the filters for reasonable inputs.
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be a non-negative integer")

        today = pd.Timestamp.now().normalize()
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, num_sales, today)
        warehouse_df = self._generate_warehouse()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            is_high = i % 2 == 0
            if is_high:
                a_value_type = "High"
                domain = ALLOWED_DOMAIN_TYPES[(i // 2) % 2]
            else:
                a_value_type = "Medium" if i % 4 == 1 else "Low"
                domain = PRIVATE_DOMAIN_TYPES[int(self.rng.integers(len(PRIVATE_DOMAIN_TYPES)))]

            brand = BRAND_NAMES[i % len(BRAND_NAMES)]
            if self.rng.random() < 0.1:
                brand = np.nan  # missing brand, to be filled during cleansing

            opening_offset = int(self.rng.integers(400, 1500))
            rows.append(
                {
                    "store_key": i + 1,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": ORG_PATHS[int(self.rng.integers(len(ORG_PATHS)))],
                    "private_domain_type": domain,
                    "a_value_type": a_value_type,
                    "opening_date": today - pd.Timedelta(days=opening_offset),
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_sales(self, store_df, num_sales, today):
        rows = []
        n = len(store_df)
        for j in range(num_sales):
            idx = j if j < n else int(self.rng.integers(n))
            store = store_df.iloc[idx]
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 1)

            if self.rng.random() < 0.03:
                # outlier: transaction before the store opened
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 60)))
            else:
                trans_date = opening + pd.Timedelta(days=int(self.rng.integers(0, span)))

            r = self.rng.random()
            if r < 0.03:
                amount = np.nan  # NULL amount
            elif r < 0.06:
                amount = -round(float(self.rng.uniform(10, 500)), 2)  # invalid amount
            else:
                amount = round(float(self.rng.uniform(50, 5000)), 2)

            row = {
                "trans_date": trans_date,
                "store_key": int(store["store_key"]),
                "amount": amount,
                "biz_id": BIZ_IDS[int(self.rng.integers(len(BIZ_IDS)))],
            }
            rows.append(row)
            if self.rng.random() < 0.03:
                rows.append(dict(row))  # duplicate record
        return pd.DataFrame(rows, columns=SALES_COLUMNS)

    def _generate_warehouse(self):
        rows = [{"biz_id": b, "git_repo": g} for b, g in zip(BIZ_IDS, GIT_REPOS)]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)
