"""Simulated multi-source data generation for high-value retail brand store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Alpha",
        "Prime Aurora",
        "Velvet Crown",
        "Noble Pearl",
        "Azure Gem",
    ]
    ORG_PATHS = [
        "North/East/Region1",
        "North/West/Region2",
        "South/Central/Region3",
        "South/East/Region4",
    ]
    DOMAIN_TYPES = [
        "Member Mall",
        "Mini Program",
        "Official Account",
        "Community Group",
    ]
    NUM_BUSINESS_GROUPS = 5
    BLANK_BRAND_RATE = 0.05
    OUTLIER_RATE = 0.03  # applied separately to each kind of dirty record

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date()) - pd.Timedelta(days=1)
        store_df = self._generate_stores(int(num_stores), today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, int(num_sales), today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            brand = self.BRANDS[int(self.rng.integers(len(self.BRANDS)))]
            if self.rng.random() < self.BLANK_BRAND_RATE:
                brand = None  # missing brand, filled during cleansing
            # Deterministic pattern guarantees High Value stores exist (40 %).
            a_value_type = "High Value" if i % 5 < 2 else "General Value"
            opening_offset = int(self.rng.integers(400, 900))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self.ORG_PATHS[int(self.rng.integers(len(self.ORG_PATHS)))],
                    "private_domain_type": self.DOMAIN_TYPES[
                        int(self.rng.integers(len(self.DOMAIN_TYPES)))
                    ],
                    "a_value_type": a_value_type,
                    "opening_date": today - pd.Timedelta(days=opening_offset),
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

    def _generate_warehouses(self):
        rows = []
        for j in range(self.NUM_BUSINESS_GROUPS):
            rows.append({"biz_id": f"BG{j + 1:03d}", "git_repo": f"wh-repo-{j + 1:02d}"})
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        rows = []
        biz_ids = warehouse_df["biz_id"].tolist()
        stores = list(
            zip(store_df["store_key"].tolist(), store_df["opening_date"].tolist())
        )
        if not stores or num_sales == 0:
            return pd.DataFrame(columns=["trans_date", "store_key", "biz_id", "amount"])

        for _ in range(num_sales):
            store_key, opening = stores[int(self.rng.integers(len(stores)))]
            biz_id = biz_ids[int(self.rng.integers(len(biz_ids)))]
            span = max((today - opening).days, 1)
            trans_date = opening + pd.Timedelta(days=int(self.rng.integers(0, span)))
            amount = round(float(self.rng.uniform(20.0, 2000.0)), 2)

            # Inject dirty records for the cleansing stage.
            r = self.rng.random()
            if r < self.OUTLIER_RATE:
                amount = np.nan  # NULL amount
            elif r < 2 * self.OUTLIER_RATE:
                amount = -abs(amount)  # non-positive amount
            elif r < 3 * self.OUTLIER_RATE:
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 30)))

            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store_key,
                    "biz_id": biz_id,
                    "amount": amount,
                }
            )
        return pd.DataFrame(rows, columns=["trans_date", "store_key", "biz_id", "amount"])
