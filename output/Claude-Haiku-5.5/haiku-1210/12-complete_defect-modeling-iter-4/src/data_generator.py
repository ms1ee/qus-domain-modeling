"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store_df     : store dimension table
  * sales_df     : sales detail table (includes some dirty records for cleansing)
  * warehouse_df : warehouse information table (biz_id -> git_repo)
"""

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
GENERAL_VALUE_TYPE = "General Value"
HIGH_VALUE_PROBABILITY = 0.6

BRAND_NAMES = [
    "Luxe Atelier",
    "Maison Orr",
    "Aurelia Jewels",
    "Velvet Crown",
    "Noble Thread",
    "Serene Leather",
]
REGIONS = ["East", "South", "North", "West", "Central"]
CITIES = ["Shanghai", "Shenzhen", "Beijing", "Chengdu", "Hangzhou"]
PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Enterprise WeChat",
    "Official App Member",
    "Brand Community",
]
BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]

HISTORY_DAYS_RANGE = (400, 1000)   # store opening happened this many days before today
SALES_WINDOW_DAYS = 365            # regular sales happen within the last year
AMOUNT_RANGE = (50.0, 3000.0)
DIRTY_RATIO = 0.08                 # share of sales rows that are deliberately dirty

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

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        now = pd.Timestamp.now().normalize()
        store_df = self._generate_stores(num_stores, now)
        sales_df = self._generate_sales(store_df, num_sales, now)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, num_stores, now):
        rng = self._rng
        rows = []
        for i in range(num_stores):
            region = REGIONS[int(rng.integers(len(REGIONS)))]
            city = CITIES[int(rng.integers(len(CITIES)))]
            brand = BRAND_NAMES[int(rng.integers(len(BRAND_NAMES)))]
            if rng.random() < 0.1:
                brand = None  # missing brand, to be filled during cleansing
            if i == 0 or rng.random() < HIGH_VALUE_PROBABILITY:
                a_type = HIGH_VALUE_TYPE
            else:
                a_type = GENERAL_VALUE_TYPE
            opening = now - pd.Timedelta(days=int(rng.integers(*HISTORY_DAYS_RANGE)))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": f"{region} Region/{city}/Store {i + 1:04d}",
                    "private_domain_type": PRIVATE_DOMAIN_TYPES[
                        int(rng.integers(len(PRIVATE_DOMAIN_TYPES)))
                    ],
                    "a_value_type": a_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    # ------------------------------------------------------------------- sales
    def _new_sale(self, store_key, date, amount):
        biz = BIZ_IDS[int(self._rng.integers(len(BIZ_IDS)))]
        return {
            "trans_date": pd.Timestamp(date).normalize(),
            "store_key": store_key,
            "amount": amount,
            "biz_id": biz,
        }

    def _generate_sales(self, store_df, num_sales, now):
        rng = self._rng
        if num_sales <= 0 or store_df.empty:
            return pd.DataFrame(columns=SALES_COLUMNS)

        stores = store_df.reset_index(drop=True)
        n = len(stores)
        dirty_count = int(round(num_sales * DIRTY_RATIO))
        clean_count = num_sales - dirty_count

        # Clean transactions: spread evenly across stores, then shuffled.
        clean = []
        assignment = rng.permutation(np.arange(clean_count) % n)
        for s_idx in assignment:
            store_key = stores.iloc[int(s_idx)]["store_key"]
            days_ago = int(rng.integers(0, SALES_WINDOW_DAYS))
            amount = round(float(rng.uniform(*AMOUNT_RANGE)), 2)
            clean.append(
                self._new_sale(store_key, now - pd.Timedelta(days=days_ago), amount)
            )

        # Dirty transactions used to exercise cleansing rules.
        dirty = []
        for k in range(dirty_count):
            kind = k % 4
            if kind in (0, 3) and not clean:
                kind = 2
            if kind == 0:
                # NULL amount
                base = clean[int(rng.integers(len(clean)))]
                dirty.append({**base, "amount": np.nan})
            elif kind == 1:
                # non-positive amount
                s = stores.iloc[int(rng.integers(n))]
                amount = 0.0 if rng.random() < 0.5 else -round(float(rng.uniform(1, 200)), 2)
                days_ago = int(rng.integers(0, SALES_WINDOW_DAYS))
                dirty.append(
                    self._new_sale(s["store_key"], now - pd.Timedelta(days=days_ago), amount)
                )
            elif kind == 2:
                # transaction before store opening date
                s = stores.iloc[int(rng.integers(n))]
                date = pd.Timestamp(s["opening_date"]) - pd.Timedelta(
                    days=int(rng.integers(1, 31))
                )
                amount = round(float(rng.uniform(*AMOUNT_RANGE)), 2)
                dirty.append(self._new_sale(s["store_key"], date, amount))
            else:
                # exact duplicate of a clean record
                base = clean[int(rng.integers(len(clean)))]
                dirty.append(dict(base))

        records = clean + dirty
        df = pd.DataFrame(records, columns=SALES_COLUMNS)
        if len(df) > 0:
            df = df.iloc[rng.permutation(len(df))].reset_index(drop=True)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"])
        df["biz_id"] = df["biz_id"].astype(str)
        df["store_key"] = df["store_key"].astype(str)
        return df

    # -------------------------------------------------------------- warehouses
    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": BIZ_IDS,
                "git_repo": [f"WH-{i + 1:02d}" for i in range(len(BIZ_IDS))],
            },
            columns=WAREHOUSE_COLUMNS,
        )
