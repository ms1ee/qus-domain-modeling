"""Simulated multi-source data generation for the store operations tool."""

from datetime import datetime

import numpy as np
import pandas as pd

from config import (
    HIGH_VALUE_LABEL,
    OTHER_PRIVATE_DOMAIN_TYPES,
    RELEVANT_PRIVATE_DOMAIN_TYPES,
)

BRAND_POOL = ["Luxora", "Maison Aurel", "Crest & Co", "Velvet Lane", "Orion Jewels"]
ORG_PATH_POOL = [
    "Greater China/East/Shanghai/Flagship",
    "Greater China/North/Beijing/Mall A",
    "Greater China/South/Shenzhen/Mall B",
    "Greater China/West/Chengdu/Mall C",
]
NUM_WAREHOUSES = 5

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

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)
        self._today = pd.Timestamp(datetime.now().date())

    def generate_store_table(self, num_stores):
        rng = self._rng
        relevant = RELEVANT_PRIVATE_DOMAIN_TYPES
        pool_all = RELEVANT_PRIVATE_DOMAIN_TYPES + OTHER_PRIVATE_DOMAIN_TYPES
        rows = []
        for i in range(num_stores):
            is_high = (i == 0) or rng.random() < 0.7
            if is_high:
                a_type = HIGH_VALUE_LABEL
                pd_type = relevant[int(rng.integers(len(relevant)))]
            else:
                a_type = "Normal Value"
                pd_type = pool_all[int(rng.integers(len(pool_all)))]
            if rng.random() < 0.1:
                brand = None  # simulated missing brand
            else:
                brand = BRAND_POOL[int(rng.integers(len(BRAND_POOL)))]
            org_path = ORG_PATH_POOL[int(rng.integers(len(ORG_PATH_POOL)))]
            opening = self._today - pd.Timedelta(days=int(rng.integers(365, 1500)))
            rows.append(
                {
                    "store_key": i + 1,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": pd_type,
                    "a_value_type": a_type,
                    "opening_date": pd.Timestamp(opening).normalize(),
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def generate_warehouse_table(self, num_warehouses=NUM_WAREHOUSES):
        rows = []
        for j in range(num_warehouses):
            rows.append({"biz_id": f"BIZ{j + 1:03d}", "git_repo": f"wh-repo-{j + 1:02d}"})
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def generate_sales_table(self, store_df, warehouse_df, num_sales):
        rng = self._rng
        high_mask = (store_df["a_value_type"] == HIGH_VALUE_LABEL) & (
            store_df["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES)
        )
        high_idx = np.flatnonzero(high_mask.to_numpy())
        biz_ids = warehouse_df["biz_id"].tolist()
        num_store_rows = len(store_df)

        records = []
        for k in range(num_sales):
            # Simulated duplicate records (exercise deduplication)
            if records and rng.random() < 0.05:
                records.append(dict(records[-1]))
                continue

            if k == 0:
                idx = int(high_idx[0]) if len(high_idx) else 0
                outlier_date = False
            else:
                idx = int(rng.integers(num_store_rows))
                outlier_date = rng.random() < 0.04

            opening = pd.Timestamp(store_df["opening_date"].iloc[idx])
            if outlier_date:
                # Simulated transaction before store opening
                trans_date = opening - pd.Timedelta(days=int(rng.integers(1, 30)))
            else:
                span = max(1, (self._today - opening).days)
                trans_date = opening + pd.Timedelta(days=int(rng.integers(0, span)))

            amount = round(float(rng.uniform(50, 5000)), 2)
            if k > 0:
                r = rng.random()
                if r < 0.03:
                    amount = 0.0  # simulated non-positive amount
                elif r < 0.06:
                    amount = None  # simulated NULL amount

            records.append(
                {
                    "trans_date": trans_date,
                    "store_key": int(store_df["store_key"].iloc[idx]),
                    "amount": amount,
                    "biz_id": biz_ids[int(rng.integers(len(biz_ids)))],
                }
            )

        df = pd.DataFrame(records, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        if int(num_stores) < 1:
            raise ValueError("num_stores must be at least 1")
        if int(num_sales) < 0:
            raise ValueError("num_sales must be non-negative")
        store_df = self.generate_store_table(int(num_stores))
        warehouse_df = self.generate_warehouse_table()
        sales_df = self.generate_sales_table(store_df, warehouse_df, int(num_sales))
        return (
            store_df.reset_index(drop=True),
            sales_df.reset_index(drop=True),
            warehouse_df.reset_index(drop=True),
        )
