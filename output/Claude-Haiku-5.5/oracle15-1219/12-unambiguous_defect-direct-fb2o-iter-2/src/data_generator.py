"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Avenue",
    "Maison Aurora",
    "Velvet Crown",
    "Golden Thread",
    "Noble Oak",
]
ORG_PATHS = [
    "East/Shanghai/Flagship",
    "East/Hangzhou/Mall",
    "North/Beijing/Outlet",
    "South/Shenzhen/Central",
    "West/Chengdu/Plaza",
]
PRIVATE_DOMAIN_TYPES = ["Private Domain", "Mini Program", "Community Group", "Membership Club"]
RELEVANT_PRIVATE_DOMAIN_TYPES = PRIVATE_DOMAIN_TYPES[:3]
VALUE_TYPES = ["High Value", "Standard", "Low Value"]
WAREHOUSE_CODES = ["BG001", "BG002", "BG003", "BG004"]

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
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df).

        Injects a few realistic anomalies into the sales table (NULL amounts,
        non-positive amounts, dates before the store opening date and duplicated
        keys) so that the cleansing steps have something to remove.
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        rows = []
        for i in range(num_stores):
            is_high = i % 2 == 0
            if is_high:
                private_type = RELEVANT_PRIVATE_DOMAIN_TYPES[(i // 2) % len(RELEVANT_PRIVATE_DOMAIN_TYPES)]
                value_type = "High Value"
            else:
                private_type = PRIVATE_DOMAIN_TYPES[int(self.rng.integers(len(PRIVATE_DOMAIN_TYPES)))]
                value_type = VALUE_TYPES[1 + int(self.rng.integers(2))]
            brand = None if i % 4 == 3 else BRAND_NAMES[i % len(BRAND_NAMES)]
            opening = pd.Timestamp("2015-01-01") + pd.Timedelta(days=int(self.rng.integers(0, 365 * 7)))
            rows.append(
                {
                    "store_key": 1000 + i,
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": ORG_PATHS[i % len(ORG_PATHS)],
                    "private_domain_type": private_type,
                    "a_value_type": value_type,
                    "opening_date": opening.normalize(),
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self):
        rows = [
            {"biz_id": code, "git_repo": f"retail-warehouse/{code.lower()}.git"}
            for code in WAREHOUSE_CODES
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        if num_sales == 0 or store_df.empty:
            return pd.DataFrame(columns=SALES_COLUMNS)

        store_keys = store_df["store_key"].tolist()
        openings = pd.to_datetime(store_df["opening_date"]).tolist()
        biz_ids = warehouse_df["biz_id"].tolist()
        today = pd.Timestamp(datetime.now()).normalize()
        n = len(store_keys)

        rows = []
        for i in range(num_sales):
            s = i % n
            opening = openings[s]
            span = max((today - opening).days, 1)
            trans_date = opening + pd.Timedelta(days=int(self.rng.integers(0, span)))
            amount = round(float(self.rng.uniform(50, 5000)), 2)
            biz = biz_ids[int(self.rng.integers(len(biz_ids)))]
            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store_keys[s],
                    "amount": amount,
                    "biz_id": biz,
                }
            )

        # Inject anomalies for the cleansing steps.
        for i, row in enumerate(rows):
            if i % 13 == 5:
                row["amount"] = np.nan
            elif i % 17 == 9:
                row["amount"] = -abs(row["amount"])
            elif i % 19 == 4:
                row["amount"] = 0.0
            elif i % 23 == 11:
                row["trans_date"] = openings[i % n] - pd.Timedelta(days=30)
            elif i % 29 == 28 and i > 0:
                prev = rows[i - 1]
                row["store_key"] = prev["store_key"]
                row["biz_id"] = prev["biz_id"]
                row["trans_date"] = prev["trans_date"]

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
