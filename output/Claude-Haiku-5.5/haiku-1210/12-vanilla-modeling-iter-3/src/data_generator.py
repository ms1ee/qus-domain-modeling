"""Simulated multi-source data generator for high-value retail store analytics."""
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxora",
        "Aurelle",
        "Maison Velt",
        "Noir and Co",
        "Prisma Lux",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    OTHER_VALUE_TYPES = ["Normal Value", "Low Value"]
    REGIONS = ["North", "South", "East", "West"]
    WAREHOUSES = [
        ("BIZ001", "repo-wh-east"),
        ("BIZ002", "repo-wh-west"),
        ("BIZ003", "repo-wh-north"),
        ("BIZ004", "repo-wh-south"),
        ("BIZ005", "repo-wh-central"),
    ]

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames.

        Anomalies (missing amounts, non-positive amounts, dates before the
        opening date, duplicate rows) are injected deliberately so that the
        cleansing stage has real work to do. Store index 0 is always a
        High Value store with an allowed private domain type, so the
        processed output is never empty for a positive num_stores/num_sales.
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())

        store_rows = []
        for i in range(num_stores):
            if i % 2 == 0:
                a_value = "High Value"
            else:
                a_value = str(self.rng.choice(self.OTHER_VALUE_TYPES))
            domain = self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)]
            if i % 7 == 6:
                brand = None  # missing brand, exercises default filling
            elif i % 7 == 5:
                brand = ""  # blank brand, exercises default filling
            else:
                brand = str(self.rng.choice(self.BRANDS))
            region = self.REGIONS[i % len(self.REGIONS)]
            opening = today - timedelta(days=int(self.rng.integers(730, 1825)))
            store_rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": f"{region}/City{i % 5 + 1}/Store{i + 1:04d}",
                    "private_domain_type": domain,
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(store_rows)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])

        sales_rows = []
        for j in range(num_sales):
            if j < num_stores:
                idx = j
            else:
                idx = int(self.rng.integers(num_stores))
            store = store_rows[idx]
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 1)
            trans = opening + timedelta(days=int(self.rng.integers(0, span + 1)))
            amount = round(float(self.rng.uniform(50, 5000)), 2)
            biz_id, _ = self.WAREHOUSES[int(self.rng.integers(len(self.WAREHOUSES)))]

            if j % 20 == 5:
                amount = None  # missing amount
            elif j % 20 == 13:
                amount = -abs(amount)  # non-positive amount
            elif j % 20 == 17:
                trans = opening - timedelta(days=int(self.rng.integers(1, 30)))  # before opening

            sales_rows.append(
                {
                    "trans_date": trans,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )
            if j % 15 == 2:
                sales_rows.append(dict(sales_rows[-1]))  # duplicate record

        sales_df = pd.DataFrame(
            sales_rows, columns=["trans_date", "store_key", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")

        warehouse_df = pd.DataFrame(self.WAREHOUSES, columns=["biz_id", "git_repo"])

        return store_df, sales_df, warehouse_df
