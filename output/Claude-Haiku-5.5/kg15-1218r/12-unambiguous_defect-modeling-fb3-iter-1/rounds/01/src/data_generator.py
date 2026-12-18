"""Simulated multi-source data generation for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = ["Luxe Atelier", "Maison Orchid", "Azure Crown", "Velvet Oak", "Noble Pearl"]
PRIVATE_DOMAIN_TYPES = ["Membership", "Community", "Mini Program", "Partner"]
ORG_PATHS = [
    "East China/Shanghai/Flagship",
    "East China/Hangzhou/Mall",
    "North China/Beijing/Department",
    "South China/Shenzhen/Outlet",
    "West China/Chengdu/Plaza",
]
A_VALUE_TYPES = ["High Value", "Standard Value"]
NUM_WAREHOUSES = 5


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        now = pd.Timestamp(datetime.now()).normalize()
        records = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one relevant high-value store.
                a_value_type = "High Value"
                private_domain_type = "Membership"
                brand = BRAND_NAMES[0]
            else:
                a_value_type = A_VALUE_TYPES[0] if self._rng.random() < 0.6 else A_VALUE_TYPES[1]
                private_domain_type = PRIVATE_DOMAIN_TYPES[int(self._rng.integers(len(PRIVATE_DOMAIN_TYPES)))]
                if self._rng.random() < 0.05:
                    brand = None  # simulated missing brand name
                else:
                    brand = BRAND_NAMES[int(self._rng.integers(len(BRAND_NAMES)))]
            org_path = ORG_PATHS[int(self._rng.integers(len(ORG_PATHS)))]
            opening_days = int(self._rng.integers(400, 1000))
            records.append({
                "store_key": f"SK{i + 1:05d}",
                "store_id": f"S{i + 1:04d}",
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_domain_type,
                "a_value_type": a_value_type,
                "opening_date": now - pd.Timedelta(days=opening_days),
            })
        store_df = pd.DataFrame(records, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_warehouses(self):
        records = []
        for k in range(NUM_WAREHOUSES):
            records.append({
                "biz_id": f"BIZ{k + 1:03d}",
                "git_repo": f"retail-warehouse-{k + 1:02d}",
            })
        return pd.DataFrame(records, columns=["biz_id", "git_repo"])

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        now = pd.Timestamp(datetime.now()).normalize()
        num_stores = len(store_df)
        biz_ids = warehouse_df["biz_id"].tolist()
        records = []

        for i in range(num_sales):
            # First rows cover every store once so that each store has transactions.
            if i < num_stores:
                store_idx = i
            else:
                store_idx = int(self._rng.integers(num_stores))
            store = store_df.iloc[store_idx]
            opening = pd.Timestamp(store["opening_date"])
            span_days = max(0, (now - opening).days)
            offset = int(self._rng.integers(0, span_days + 1))
            trans_date = opening + pd.Timedelta(days=offset)
            biz_id = biz_ids[int(self._rng.integers(len(biz_ids)))]
            amount = round(float(self._rng.uniform(50.0, 5000.0)), 2)

            # Inject some abnormal records for the cleansing step (not for the first rows).
            if i >= num_stores:
                r = self._rng.random()
                if r < 0.03:
                    amount = np.nan
                elif r < 0.05:
                    amount = -abs(amount) if self._rng.random() < 0.5 else 0.0
                elif r < 0.07:
                    trans_date = opening - pd.Timedelta(days=int(self._rng.integers(1, 30)))

            row = {
                "trans_date": trans_date,
                "store_key": store["store_key"],
                "amount": amount,
                "biz_id": biz_id,
            }
            records.append(row)

            # Inject occasional exact duplicates for the deduplication step.
            if self._rng.random() < 0.03:
                records.append(dict(row))

        sales_df = pd.DataFrame(records, columns=["trans_date", "store_key", "amount", "biz_id"])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce").astype(float)
        return sales_df
