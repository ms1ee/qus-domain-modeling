"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store_df     - store dimension table
  * sales_df     - sales detail table
  * warehouse_df - warehouse information table
"""

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
OTHER_VALUE_TYPES = ["Medium", "Low"]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise", "Online Only"]
BRANDS = ["Luxe Maison", "Aurora Jewels", "Velvet Atelier", "Noble Timepiece", "Crystal Bloom"]
REGIONS = ["East China", "North China", "South China", "West China"]
CITIES = ["Shanghai", "Beijing", "Shenzhen", "Chengdu", "Hangzhou"]
WAREHOUSES = [
    ("BIZ001", "wh-east-01"),
    ("BIZ002", "wh-north-02"),
    ("BIZ003", "wh-south-03"),
    ("BIZ004", "wh-west-04"),
    ("BIZ005", "wh-central-05"),
]

STORE_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path",
    "private_domain_type", "a_value_type", "opening_date",
]
SALES_COLUMNS = ["store_key", "trans_date", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables with some dirty data
    (missing brands, NULL amounts, non-positive amounts, pre-opening dates,
    duplicated records) so that the cleansing steps have something to do."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, int(num_sales))
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _choice(self, items):
        return items[int(self._rng.integers(len(items)))]

    def _generate_stores(self, num_stores):
        today = pd.Timestamp.now().normalize()
        rows = []
        for i in range(max(0, num_stores)):
            store_key = i + 1
            store_id = f"S{store_key:04d}"
            if i == 0:
                # Guarantee at least one store that passes all filters.
                a_value_type = HIGH_VALUE_TYPE
                private_domain = "Headquarters Direct"
            else:
                if self._rng.random() < 0.4:
                    a_value_type = HIGH_VALUE_TYPE
                else:
                    a_value_type = self._choice(OTHER_VALUE_TYPES)
                private_domain = self._choice(PRIVATE_DOMAIN_TYPES)
            brand = None if self._rng.random() < 0.1 else self._choice(BRANDS)
            region = self._choice(REGIONS)
            city = self._choice(CITIES)
            org_path = f"{region}/{city}/{store_id}"
            opening = today - pd.Timedelta(days=int(self._rng.integers(200, 1000)))
            rows.append({
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_domain,
                "a_value_type": a_value_type,
                "opening_date": opening,
            })
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self):
        return pd.DataFrame(WAREHOUSES, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        if store_df.empty or num_sales <= 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        today = pd.Timestamp.now().normalize()
        biz_ids = warehouse_df["biz_id"].tolist()
        store_keys = store_df["store_key"].tolist()
        openings = [pd.Timestamp(x) for x in store_df["opening_date"].tolist()]
        n_stores = len(store_keys)

        rows = []
        for j in range(num_sales):
            idx = j % n_stores
            opening = openings[idx]
            span = max((today - opening).days, 1)
            trans = opening + pd.Timedelta(days=int(self._rng.integers(0, span)))
            amount = round(float(self._rng.uniform(50, 2000)), 2)

            r = self._rng.random()
            if r < 0.03:
                amount = np.nan                       # NULL amount
            elif r < 0.06:
                amount = -round(float(self._rng.uniform(1, 100)), 2)  # non-positive
            elif r < 0.09:
                trans = opening - pd.Timedelta(days=int(self._rng.integers(1, 60)))  # before opening

            rows.append({
                "store_key": store_keys[idx],
                "trans_date": trans,
                "amount": amount,
                "biz_id": self._choice(biz_ids),
            })

        # Duplicated records (same biz_id + trans_date + store)
        n_dup = int(round(num_sales * 0.05))
        for _ in range(n_dup):
            src = rows[int(self._rng.integers(len(rows)))]
            rows.append(dict(src))

        # Shuffle rows
        perm = self._rng.permutation(len(rows))
        rows = [rows[k] for k in perm]

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
