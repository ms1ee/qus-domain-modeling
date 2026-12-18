"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Aurora Jewelry",
        "Lumen Watches",
        "Velvet Leather",
        "Crest Cosmetics",
        "Summit Apparel",
    ]
    ORG_PATHS = [
        "East China/Shanghai/Region-01",
        "East China/Hangzhou/Region-02",
        "North China/Beijing/Region-03",
        "South China/Shenzhen/Region-04",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
    GIT_REPOS = ["wh-east-01", "wh-east-02", "wh-north-01", "wh-south-01", "wh-south-02"]
    HISTORY_DAYS = 730

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be a non-negative integer")

        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, num_sales, today)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            # Roughly two thirds of stores are High Value; the rest are Standard.
            a_value_type = "Standard" if i % 3 == 2 else "High Value"
            brand = self.BRANDS[i % len(self.BRANDS)]
            if i % 7 == 6:
                brand = None  # simulate missing brand information
            opening_offset = int(self.rng.integers(900, 2000))
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": f"S{store_key:05d}",
                    "brand_name": brand,
                    "org_path": self.ORG_PATHS[i % len(self.ORG_PATHS)],
                    "private_domain_type": self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)],
                    "a_value_type": a_value_type,
                    "opening_date": today - pd.Timedelta(days=opening_offset),
                }
            )
        store_df = pd.DataFrame(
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
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_sales(self, store_df, num_sales, today):
        keys = store_df["store_key"].to_numpy()
        openings = list(pd.to_datetime(store_df["opening_date"]))
        history_start = today - pd.Timedelta(days=self.HISTORY_DAYS)
        latest = today - pd.Timedelta(days=1)

        rows = []
        for _ in range(num_sales):
            idx = int(self.rng.integers(0, len(store_df)))
            opening = openings[idx]
            start = max(opening, history_start)
            span = max((latest - start).days, 0)
            trans_date = start + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            amount = round(float(self.rng.uniform(50.0, 5000.0)), 2)

            roll = float(self.rng.random())
            if roll < 0.04:
                amount = np.nan  # NULL amount
            elif roll < 0.07:
                amount = -amount  # abnormal non-positive amount
            elif roll < 0.10:
                # transaction earlier than store opening date
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 60)))

            biz_id = self.BIZ_IDS[int(self.rng.integers(0, len(self.BIZ_IDS)))]
            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": int(keys[idx]),
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

        sales_df = pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce").astype(float)
        return sales_df

    def _generate_warehouses(self):
        rows = [
            {"biz_id": biz, "git_repo": self.GIT_REPOS[i % len(self.GIT_REPOS)]}
            for i, biz in enumerate(self.BIZ_IDS)
        ]
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])
