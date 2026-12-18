"""Simulated multi-source data generation for high-value retail store analytics."""
from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewelry",
        "Velvet Watch Co",
        "Noble Leather",
        "Crystal Parfum",
        "Orion Boutique",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = ["Enterprise WeChat", "Mini Program", "App Member", "Offline Only"]
    RELEVANT_TYPES = ["Enterprise WeChat", "Mini Program", "App Member"]
    HIGH_VALUE = "High Value"
    NORMAL_VALUE = "Normal Value"
    HIGH_VALUE_RATIO = 0.7
    BRAND_MISSING_RATIO = 0.1
    OUTLIER_BEFORE_OPEN_RATIO = 0.05
    NULL_AMOUNT_RATIO = 0.03
    NONPOSITIVE_AMOUNT_RATIO = 0.03
    DUPLICATE_RATIO = 0.04

    SALES_COLUMNS = ["trans_date", "store_key", "store_id", "biz_id", "amount"]

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())
        num_biz = max(2, num_stores // 3)
        biz_ids = [f"BIZ{k:03d}" for k in range(1, num_biz + 1)]

        warehouse_df = self._generate_warehouses(biz_ids)
        store_df = self._generate_stores(num_stores, today)
        store_biz = [biz_ids[i % num_biz] for i in range(num_stores)]
        sales_df = self._generate_sales(store_df, store_biz, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_warehouses(self, biz_ids):
        return pd.DataFrame(
            {
                "biz_id": biz_ids,
                "git_repo": [f"warehouse-{k:02d}-repo" for k in range(1, len(biz_ids) + 1)],
            }
        )

    def _generate_stores(self, num_stores, today):
        n_high = max(1, int(round(num_stores * self.HIGH_VALUE_RATIO)))
        rows = []
        for i in range(num_stores):
            is_high = i < n_high
            if is_high:
                private_domain = self.RELEVANT_TYPES[i % len(self.RELEVANT_TYPES)]
                value_type = self.HIGH_VALUE
            else:
                private_domain = self.PRIVATE_DOMAIN_TYPES[
                    int(self.rng.integers(len(self.PRIVATE_DOMAIN_TYPES)))
                ]
                value_type = self.NORMAL_VALUE
            if self.rng.random() < self.BRAND_MISSING_RATIO:
                brand = None
            else:
                brand = self.BRANDS[int(self.rng.integers(len(self.BRANDS)))]
            opening = today - pd.Timedelta(days=int(self.rng.integers(365, 1096)))
            rows.append(
                {
                    "store_key": 1000 + i,
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": self.ORG_PATHS[int(self.rng.integers(len(self.ORG_PATHS)))],
                    "private_domain_type": private_domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows)

    def _generate_sales(self, store_df, store_biz, num_sales, today):
        stores = store_df.to_dict("records")
        n = len(stores)
        rows = []
        for _ in range(num_sales):
            idx = int(self.rng.integers(0, n))
            store = stores[idx]
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 0)
            if self.rng.random() < self.OUTLIER_BEFORE_OPEN_RATIO:
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 31)))
            else:
                trans_date = opening + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))

            r = self.rng.random()
            if r < self.NULL_AMOUNT_RATIO:
                amount = np.nan
            elif r < self.NULL_AMOUNT_RATIO + self.NONPOSITIVE_AMOUNT_RATIO:
                if self.rng.random() < 0.5:
                    amount = 0.0
                else:
                    amount = float(round(-self.rng.uniform(0.01, 50.0), 2))
            else:
                amount = float(round(self.rng.uniform(20.0, 2000.0), 2))

            row = {
                "trans_date": trans_date,
                "store_key": store["store_key"],
                "store_id": store["store_id"],
                "biz_id": store_biz[idx],
                "amount": amount,
            }
            rows.append(row)
            if self.rng.random() < self.DUPLICATE_RATIO:
                rows.append(dict(row))
        return pd.DataFrame(rows, columns=self.SALES_COLUMNS)
