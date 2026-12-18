"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = ["Luxe Avenue", "Maison Prime", "Aurora Boutique", "Crown & Co", "Velvet Lane"]
ORG_PATHS = [
    "East/Shanghai/Flagship",
    "East/Hangzhou/Mall",
    "North/Beijing/Center",
    "South/Shenzhen/Outlet",
]
PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "App Membership",
]
NUM_BUSINESS_GROUPS = 4

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0 or num_sales <= 0:
            raise ValueError("num_stores and num_sales must be positive integers")

        today = pd.Timestamp(datetime.now().date())
        warehouse_df = self._generate_warehouses()
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, num_sales, today, warehouse_df)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ helpers
    def _generate_warehouses(self):
        rows = [
            {"biz_id": f"BIZ{i + 1:03d}", "git_repo": f"WH-{i + 1:03d}"}
            for i in range(NUM_BUSINESS_GROUPS)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            brand = BRANDS[i % len(BRANDS)]
            if i % 7 == 3:
                brand = None  # missing brand, cleaned later to 'Unknown Brand'
            if i % 2 == 0:
                a_value = "High Value"
            elif i % 4 == 1:
                a_value = "Normal Value"
            else:
                a_value = "Low Value"
            opening = today - pd.Timedelta(days=int(self._rng.integers(365, 1000)))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"ST{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": ORG_PATHS[i % len(ORG_PATHS)],
                    "private_domain_type": PRIVATE_DOMAIN_TYPES[
                        int(self._rng.integers(len(PRIVATE_DOMAIN_TYPES)))
                    ],
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_sales(self, store_df, num_sales, today, warehouse_df):
        biz_ids = warehouse_df["biz_id"].tolist()
        stores = store_df.to_dict("records")
        n = len(stores)
        rows = []

        for i in range(num_sales):
            store = stores[i % n]
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 1)
            biz = biz_ids[int(self._rng.integers(len(biz_ids)))]
            valid_date = opening + pd.Timedelta(days=int(self._rng.integers(0, span)))
            valid_amount = round(float(self._rng.uniform(10, 2000)), 2)

            if i < n:
                # Baseline valid record for every store guarantees non-empty output.
                trans_date = valid_date
                amount = valid_amount
            else:
                r = self._rng.random()
                trans_date = valid_date
                amount = valid_amount
                if r < 0.05:
                    amount = None  # NULL amount
                elif r < 0.08:
                    amount = -round(float(self._rng.uniform(1, 500)), 2)  # abnormal amount
                elif r < 0.10:
                    trans_date = opening - pd.Timedelta(days=int(self._rng.integers(1, 60)))
                    # transaction before store opening date
                if i >= n and rows and self._rng.random() < 0.03:
                    # duplicate of the previous record (same composite key), different amount
                    row = dict(rows[-1])
                    row["amount"] = valid_amount
                    rows.append(row)
                    continue

            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store["store_key"],
                    "store_id": store["store_id"],
                    "amount": amount,
                    "biz_id": biz,
                }
            )

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
