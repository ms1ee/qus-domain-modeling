"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd

RELEVANT_PRIVATE_DOMAIN_TYPES = ["Community Group", "Mini Program", "Official Account", "App Member"]
OTHER_PRIVATE_DOMAIN_TYPES = ["Offline Member", "Unassigned"]
BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewelry",
    "Maison Verde",
    "Crystal Oak",
    "Velvet Lane",
    "Noble Timepiece",
]
REGIONS = ["East", "West", "North", "South"]
CITIES = ["Shanghai", "Shenzhen", "Beijing", "Chengdu", "Hangzhou"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        now = pd.Timestamp.now().normalize()
        store_df = self._generate_stores(num_stores, now)
        warehouse_df = self._generate_warehouses(num_stores)
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df, now)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, now):
        rng = self.rng
        rows = []
        pool = RELEVANT_PRIVATE_DOMAIN_TYPES + OTHER_PRIVATE_DOMAIN_TYPES
        for k in range(1, num_stores + 1):
            store_id = f"S{k:05d}"
            # Some brand names are intentionally missing to exercise cleansing.
            brand = None if rng.random() < 0.1 else str(rng.choice(BRAND_NAMES))
            if k == 1:
                a_value_type = "High Value"
                private_domain_type = RELEVANT_PRIVATE_DOMAIN_TYPES[0]
            else:
                a_value_type = "High Value" if rng.random() < 0.5 else "Normal Value"
                private_domain_type = str(rng.choice(pool))
            region = str(rng.choice(REGIONS))
            city = str(rng.choice(CITIES))
            org_path = f"{region}/{city}/Store {k}"
            opening_date = now - pd.Timedelta(days=int(rng.integers(400, 801)))
            rows.append(
                {
                    "store_key": k,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_domain_type,
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
                }
            )
        return pd.DataFrame(
            rows,
            columns=[
                "store_key",
                "store_id",
                "brand_name",
                "org_path",
                "private_domain_type",
                "a_value_type",
                "opening_date",
            ],
        )

    def _generate_warehouses(self, num_stores):
        num_wh = min(5, max(2, num_stores))
        rows = []
        for i in range(1, num_wh + 1):
            rows.append(
                {
                    "biz_id": f"BIZ{i:03d}",
                    "git_repo": f"wh-{REGIONS[i % len(REGIONS)].lower()}-{i:02d}",
                }
            )
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_sales(self, num_sales, store_df, warehouse_df, now):
        rng = self.rng
        n_store = len(store_df)
        biz_ids = warehouse_df["biz_id"].tolist()
        rows = []
        for i in range(num_sales):
            # The first pass covers every store once so that no store is left without sales.
            idx = i if i < n_store else int(rng.integers(n_store))
            store = store_df.iloc[idx]
            dirty = i >= n_store
            days_ago = int(rng.integers(0, 381))
            trans_date = now - pd.Timedelta(days=days_ago)
            if dirty and rng.random() < 0.02:
                # Transaction before store opening (outlier).
                trans_date = pd.Timestamp(store["opening_date"]) - pd.Timedelta(days=30)
            amount = round(float(rng.uniform(50, 1000)), 2)
            if dirty:
                r = rng.random()
                if r < 0.03:
                    amount = None
                elif r < 0.06:
                    amount = -amount
            row = {
                "trans_date": trans_date,
                "store_key": int(store["store_key"]),
                "store_id": str(store["store_id"]),
                "amount": amount,
                "biz_id": str(rng.choice(biz_ids)),
            }
            rows.append(row)
            if dirty and rng.random() < 0.03:
                # Exact duplicate record (deduplication target).
                rows.append(dict(row))
        return pd.DataFrame(
            rows, columns=["trans_date", "store_key", "store_id", "amount", "biz_id"]
        )
