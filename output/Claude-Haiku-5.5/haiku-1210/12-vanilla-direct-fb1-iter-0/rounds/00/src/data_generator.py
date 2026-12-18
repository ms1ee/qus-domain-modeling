"""Simulated multi-source dataset generator for high-value store analytics."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
STANDARD_TYPE = "Standard"
DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise"]
BRANDS = ["Luxe Atelier", "Aurora Jewels", "Velvet Timepiece", "Noble Leather", "Crystal Bloom"]
ORG_PATHS = [
    "Group/East/Region-01",
    "Group/West/Region-02",
    "Group/North/Region-03",
    "Group/South/Region-04",
]
NUM_WAREHOUSES = 4


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")
        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, int(num_sales), warehouse_df)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        end_date = datetime.now() - timedelta(days=1)
        rows = []
        for i in range(num_stores):
            key = i + 1
            if i == 0:
                # Guarantee at least one store that passes the business filters.
                a_type = HIGH_VALUE_TYPE
                domain = "Headquarters Direct"
                brand = BRANDS[0]
            else:
                a_type = HIGH_VALUE_TYPE if self.rng.random() < 0.7 else STANDARD_TYPE
                domain = DOMAIN_TYPES[int(self.rng.integers(len(DOMAIN_TYPES)))]
                brand = None if self.rng.random() < 0.1 else BRANDS[int(self.rng.integers(len(BRANDS)))]
            opening = datetime(2019, 1, 1) + timedelta(days=int(self.rng.integers(0, 365 * 3)))
            rows.append({
                "store_key": key,
                "store_id": f"ST{key:05d}",
                "brand_name": brand,
                "org_path": ORG_PATHS[int(self.rng.integers(len(ORG_PATHS)))],
                "private_domain_type": domain,
                "a_value_type": a_type,
                "opening_date": pd.Timestamp(opening),
            })
        store_df = pd.DataFrame(rows)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_warehouses(self):
        rows = []
        for biz in range(1, NUM_WAREHOUSES + 1):
            rows.append({
                "biz_id": biz,
                "git_repo": f"retail-ops-wh{biz:02d}",
            })
        return pd.DataFrame(rows)

    def _generate_sales(self, store_df, num_sales, warehouse_df):
        end_date = datetime.now() - timedelta(days=1)
        openings = store_df["opening_date"].tolist()
        store_keys = store_df["store_key"].tolist()
        biz_ids = warehouse_df["biz_id"].tolist()
        rows = []
        for j in range(num_sales):
            idx = 0 if j == 0 else int(self.rng.integers(len(store_keys)))
            op = pd.Timestamp(openings[idx]).to_pydatetime()
            span = max((end_date - op).days, 1)
            trans = op + timedelta(days=int(self.rng.integers(0, span)))
            amount = round(float(self.rng.uniform(20, 2000)), 2)
            if j > 0:
                r = self.rng.random()
                if r < 0.03:
                    amount = np.nan                      # NULL amount
                elif r < 0.06:
                    amount = -abs(amount)                # abnormal non-positive amount
                elif r < 0.09:
                    trans = op - timedelta(days=int(self.rng.integers(1, 30)))  # before opening
            rows.append({
                "trans_date": pd.Timestamp(trans),
                "store_key": store_keys[idx],
                "amount": amount,
                "biz_id": biz_ids[int(self.rng.integers(len(biz_ids)))],
            })
        sales_df = pd.DataFrame(rows)
        # Add some exact duplicate rows to exercise deduplication.
        num_dups = max(1, int(num_sales * 0.05))
        dup_idx = self.rng.integers(0, len(sales_df), size=num_dups)
        sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx]], ignore_index=True)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df
