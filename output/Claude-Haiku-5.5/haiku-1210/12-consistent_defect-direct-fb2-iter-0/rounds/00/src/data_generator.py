"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames:
  * store_df     - store dimension table
  * sales_df     - sales detail table (includes a few dirty records for cleansing)
  * warehouse_df - warehouse information table (biz_id -> git_repo)
"""

import random
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High"
VALUE_TYPES = ["High", "Medium", "Low"]
VALUE_TYPE_WEIGHTS = [0.5, 0.3, 0.2]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
BRANDS = ["Lumiere", "Aurora Atelier", "Nordic Oak", "Velvet Lane", "Crimson Gate"]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/East/Hangzhou",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]
BIZ_IDS = ["BIZ01", "BIZ02", "BIZ03", "BIZ04"]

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

    def __init__(self, seed=42):
        self._rng = random.Random(seed)
        self._np_rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)
        today = pd.Timestamp(datetime.now()).normalize()

        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Store dimension table
    # ------------------------------------------------------------------
    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            if i == 0:
                value_type = HIGH_VALUE_TYPE
                domain = "Headquarters Direct"
            elif i == 1:
                value_type = HIGH_VALUE_TYPE
                domain = "Regional Focus"
            else:
                value_type = self._rng.choices(VALUE_TYPES, weights=VALUE_TYPE_WEIGHTS)[0]
                domain = self._rng.choice(PRIVATE_DOMAIN_TYPES)

            brand = None if self._rng.random() < 0.1 else self._rng.choice(BRANDS)
            org_path = self._rng.choice(ORG_PATHS)
            opening_date = today - pd.Timedelta(days=self._rng.randint(365 * 2, 365 * 5))

            rows.append(
                {
                    "store_key": store_key,
                    "store_id": f"S{store_key:05d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening_date,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    # ------------------------------------------------------------------
    # Warehouse information table
    # ------------------------------------------------------------------
    def _generate_warehouses(self):
        rows = [
            {"biz_id": biz_id, "git_repo": f"git-warehouse-{biz_id.lower()}"}
            for biz_id in BIZ_IDS
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    # ------------------------------------------------------------------
    # Sales detail table
    # ------------------------------------------------------------------
    def _generate_sales(self, store_df, num_sales, today):
        stores = store_df.to_dict("records")
        n = len(stores)
        rows = []
        for j in range(num_sales):
            # The first n transactions guarantee every store has clean records.
            idx = j if j < n else self._rng.randrange(n)
            store = stores[idx]

            span_days = max((today - store["opening_date"]).days, 1)
            trans_date = store["opening_date"] + pd.Timedelta(
                days=self._rng.randrange(span_days)
            )
            amount = round(float(self._np_rng.lognormal(mean=6.0, sigma=0.8)), 2)
            biz_id = BIZ_IDS[idx % len(BIZ_IDS)]

            if j >= n:
                roll = self._rng.random()
                if roll < 0.03:
                    amount = None  # NULL amount
                elif roll < 0.06:
                    amount = -amount  # abnormal non-positive amount
                elif roll < 0.09:
                    # transaction before the store opening date
                    trans_date = store["opening_date"] - pd.Timedelta(
                        days=self._rng.randint(1, 30)
                    )
                elif roll < 0.12 and rows:
                    # exact duplicate of the previous record
                    rows.append(dict(rows[-1]))
                    continue

            rows.append(
                {
                    "store_key": store["store_key"],
                    "store_id": store["store_id"],
                    "trans_date": trans_date,
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        return df
