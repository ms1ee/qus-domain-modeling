"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    HIGH_VALUE_TYPE = "High Value"
    OTHER_VALUE_TYPES = ["Normal Value", "Low Value"]
    BRANDS = [
        "Luxora",
        "Aurelle",
        "Maison Verde",
        "Crestline",
        "Velvet Oak",
        "Nordic Pearl",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    DOMAIN_TYPES = ["Member Mall", "Mini Program", "Official Account", "Private App"]
    OPENING_START = pd.Timestamp("2022-01-01")
    OPENING_SPAN_DAYS = 730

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

        warehouse_df = self._generate_warehouse()
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_warehouse(self):
        rows = [
            {"biz_id": f"BG{i:03d}", "git_repo": f"wh-repo-{i:03d}"}
            for i in range(1, 6)
        ]
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_stores(self, num_stores):
        rows = []
        for key in range(1, num_stores + 1):
            brand = self.BRANDS[self.rng.integers(0, len(self.BRANDS))]
            if self.rng.random() < 0.1:
                brand = None  # simulate missing brand information
            org_path = self.ORG_PATHS[self.rng.integers(0, len(self.ORG_PATHS))]
            domain = self.DOMAIN_TYPES[self.rng.integers(0, len(self.DOMAIN_TYPES))]
            if key == 1 or self.rng.random() < 0.6:
                value_type = self.HIGH_VALUE_TYPE
            else:
                value_type = self.OTHER_VALUE_TYPES[
                    self.rng.integers(0, len(self.OTHER_VALUE_TYPES))
                ]
            opening = self.OPENING_START + pd.Timedelta(
                days=int(self.rng.integers(0, self.OPENING_SPAN_DAYS))
            )
            rows.append(
                {
                    "store_key": key,
                    "store_id": f"S{key:05d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain,
                    "a_value_type": value_type,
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

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        today = pd.Timestamp(datetime.now().date())
        keys = store_df["store_key"].tolist()
        openings = store_df["opening_date"].tolist()
        biz_ids = warehouse_df["biz_id"].tolist()

        rows = []
        for _ in range(num_sales):
            idx = int(self.rng.integers(0, len(keys)))
            key = keys[idx]
            opening = openings[idx]
            span = max((today - opening).days, 0)
            trans_date = opening + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            amount = round(float(self.rng.uniform(20, 8000)), 2)
            biz_id = biz_ids[int(self.rng.integers(0, len(biz_ids)))]

            r = self.rng.random()
            if r < 0.03:
                amount = np.nan  # NULL amount
            elif r < 0.05:
                amount = -amount if self.rng.random() < 0.5 else 0.0  # abnormal amount
            elif r < 0.07:
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 31)))

            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": key,
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )
            if rows and self.rng.random() < 0.03:
                rows.append(dict(rows[-1]))  # duplicate record

        return pd.DataFrame(
            rows, columns=["trans_date", "store_key", "amount", "biz_id"]
        )
