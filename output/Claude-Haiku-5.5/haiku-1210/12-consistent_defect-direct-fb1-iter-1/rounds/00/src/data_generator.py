"""Simulated multi-source data generator for high-value retail store analytics."""

from typing import Optional, Tuple

import numpy as np
import pandas as pd


HIGH_VALUE_TYPE = "High Value"
OTHER_VALUE_TYPES = ["Medium Value", "Low Value"]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
BRANDS = ["Luxe Atelier", "Aurora Jewels", "Maison Noir", "Velvet Timepiece"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables.

    The generated data intentionally contains some dirty records (NULL amounts,
    non-positive amounts, transactions before the opening date, duplicates and
    missing brand names) so that the cleansing logic has something to handle.
    """

    def __init__(self, seed: Optional[int] = None):
        self.rng = np.random.default_rng(seed)
        self.now = pd.Timestamp.now().normalize()

    def generate_all_data(self, num_stores, num_sales) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))

        store_df = self._generate_stores(num_stores)
        num_biz = max(1, (num_stores + 2) // 3)
        biz_map = [f"BG{(i % num_biz) + 1:02d}" for i in range(num_stores)]
        warehouse_df = self._generate_warehouses(num_biz)
        sales_df = self._generate_sales(store_df, num_sales, biz_map)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores: int) -> pd.DataFrame:
        rows = []
        for i in range(num_stores):
            key = i + 1
            if i % 2 == 0:
                a_type = HIGH_VALUE_TYPE
            else:
                a_type = OTHER_VALUE_TYPES[i % len(OTHER_VALUE_TYPES)]
            pd_type = PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)]
            brand = None if i % 4 == 2 else BRANDS[i % len(BRANDS)]
            opening = self.now - pd.Timedelta(days=int(self.rng.integers(700, 900)))
            rows.append({
                "store_key": key,
                "store_id": f"S{key:04d}",
                "brand_name": brand,
                "org_path": f"HQ/Region-{i % 4 + 1:02d}/Area-{i % 3 + 1:02d}/S{key:04d}",
                "private_domain_type": pd_type,
                "a_value_type": a_type,
                "opening_date": opening,
            })
        return pd.DataFrame(rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])

    def _generate_warehouses(self, num_biz: int) -> pd.DataFrame:
        rows = [
            {"biz_id": f"BG{j + 1:02d}", "git_repo": f"git-warehouse-{j + 1:02d}"}
            for j in range(num_biz)
        ]
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_sales(self, store_df: pd.DataFrame, num_sales: int, biz_map) -> pd.DataFrame:
        records = []
        n = len(store_df)
        for i in range(num_sales):
            s_idx = i % n
            store = store_df.iloc[s_idx]
            if i > 0 and i % 10 == 9:
                # Outlier: transaction before the store opening date
                trans_date = pd.Timestamp(store["opening_date"]) - pd.Timedelta(days=5)
            else:
                trans_date = self.now - pd.Timedelta(days=int(self.rng.integers(0, 650)))
            amount = round(float(self.rng.uniform(50, 5000)), 2)
            if i > 0 and i % 10 == 3:
                amount = np.nan  # NULL amount
            elif i > 0 and i % 10 == 5:
                amount = -amount  # non-positive amount
            rec = {
                "trans_date": trans_date,
                "store_key": int(store["store_key"]),
                "amount": amount,
                "biz_id": biz_map[s_idx],
            }
            records.append(rec)
            if i > 0 and i % 10 == 8:
                records.append(dict(rec))  # duplicate record
        return pd.DataFrame(records, columns=["trans_date", "store_key", "amount", "biz_id"])
