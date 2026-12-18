"""Simulated multi-source data generator for the high-value store analytics tool."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE = "High Value"
NORMAL_VALUE = "Normal Value"
BRANDS = ["Aurora", "Lumina", "Velvet", "Nordic", "Maison"]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/East/Hangzhou",
    "HQ/North/Beijing",
    "HQ/South/Guangzhou",
    "HQ/West/Chengdu",
]
PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat", "App"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        today = pd.Timestamp(datetime.now().date())
        warehouse_df = self._generate_warehouse(max(3, num_stores // 2))
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_warehouse(self, count):
        rows = [
            {"biz_id": f"BIZ{i:03d}", "git_repo": f"WH-{i:03d}"}
            for i in range(1, count + 1)
        ]
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            if i == 0:
                a_type = HIGH_VALUE  # guarantee at least one high-value store
            else:
                a_type = HIGH_VALUE if self.rng.random() < 0.5 else NORMAL_VALUE
            brand = BRANDS[int(self.rng.integers(len(BRANDS)))]
            if i > 0 and self.rng.random() < 0.1:
                brand = None  # simulate missing brand information
            days_ago = int(self.rng.integers(365, 1095))
            opening = today - pd.Timedelta(days=days_ago)
            rows.append(
                {
                    "store_key": 1000 + i,
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": ORG_PATHS[int(self.rng.integers(len(ORG_PATHS)))],
                    "private_domain_type": PRIVATE_DOMAIN_TYPES[
                        int(self.rng.integers(len(PRIVATE_DOMAIN_TYPES)))
                    ],
                    "a_value_type": a_type,
                    "opening_date": opening,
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

    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        num_stores = len(store_df)
        biz_ids = warehouse_df["biz_id"].tolist()
        rows = []
        for k in range(num_sales):
            # the first rows cover every store once so that each store has data
            if k < num_stores:
                s_idx = k
            else:
                s_idx = int(self.rng.integers(num_stores))
            store = store_df.iloc[s_idx]
            opening = pd.Timestamp(store["opening_date"])
            span = max(1, (today - opening).days)
            offset = int(self.rng.integers(0, span + 1))
            trans_date = opening + pd.Timedelta(days=offset)
            amount = round(float(self.rng.uniform(100, 5000)), 2)
            biz = biz_ids[int(self.rng.integers(len(biz_ids)))]
            row = {
                "sale_id": k + 1,
                "trans_date": trans_date,
                "store_key": int(store["store_key"]),
                "amount": amount,
                "biz_id": biz,
            }
            # inject dirty records only after the guaranteed-clean prefix
            if k >= num_stores:
                r = self.rng.random()
                if r < 0.04:
                    row["amount"] = np.nan
                elif r < 0.08:
                    row["amount"] = round(-float(self.rng.uniform(0, 100)), 2)
                elif r < 0.12:
                    row["trans_date"] = opening - pd.Timedelta(
                        days=int(self.rng.integers(1, 30))
                    )
            rows.append(row)
            if k >= num_stores and self.rng.random() < 0.03:
                rows.append(dict(row))  # duplicate record for deduplication
        return pd.DataFrame(
            rows,
            columns=["sale_id", "trans_date", "store_key", "amount", "biz_id"],
        )
