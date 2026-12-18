"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    BRANDS = ["Luxe Atelier", "Maison Orion", "Aurora Jewels", "Velvet Bloom", "Crest & Co"]
    REGIONS = ["East", "North", "South", "West"]
    CITIES = ["Shanghai", "Beijing", "Shenzhen", "Chengdu", "Hangzhou"]
    OTHER_A_VALUE_TYPES = ["Medium", "Low"]

    STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
    ]
    SALES_COLUMNS = ["store_key", "biz_id", "trans_date", "amount"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed: int = 42):
        self.seed = seed
        self._rng = np.random.default_rng(seed)
        self._py_rng = random.Random(seed)

    def generate_all_data(self, num_stores: int, num_sales: int):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores <= 0:
            raise ValueError("num_stores must be positive")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        now = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

        # Warehouse information table (business group -> warehouse repo)
        num_biz = max(2, num_stores // 3 + 1)
        biz_ids = [f"BG{j:02d}" for j in range(1, num_biz + 1)]
        warehouse_df = pd.DataFrame({
            "biz_id": biz_ids,
            "git_repo": [f"warehouse-{j:02d}" for j in range(1, num_biz + 1)],
        })

        # Store dimension table
        store_rows = []
        store_biz = {}
        for i in range(num_stores):
            key = i + 1
            if i < 2:
                a_type = "High"
            elif self._rng.random() < 0.6:
                a_type = "High"
            else:
                a_type = self._py_rng.choice(self.OTHER_A_VALUE_TYPES)
            brand = None if self._rng.random() < 0.10 else self._py_rng.choice(self.BRANDS)
            region = self._py_rng.choice(self.REGIONS)
            city = self._py_rng.choice(self.CITIES)
            store_biz[key] = biz_ids[i % num_biz]
            store_rows.append({
                "store_key": key,
                "store_id": f"S{key:04d}",
                "brand_name": brand,
                "org_path": f"HQ/{region}/{city}",
                "private_domain_type": self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)],
                "a_value_type": a_type,
                "opening_date": now - timedelta(days=int(self._rng.integers(400, 1200))),
            })

        # Sales detail table, including some dirty records
        sales_rows = []
        for _ in range(num_sales):
            store = store_rows[int(self._rng.integers(0, num_stores))]
            opening = store["opening_date"]
            lo = max(opening, now - timedelta(days=365))
            span = max((now - lo).days, 0)
            trans = lo + timedelta(days=int(self._rng.integers(0, span + 1)))
            amount = round(float(self._rng.uniform(50, 3000)), 2)

            r = self._rng.random()
            if r < 0.05:
                amount = None  # NULL amount
            elif r < 0.10:
                amount = 0.0 if self._rng.random() < 0.5 else -abs(amount)  # non-positive amount
            elif r < 0.15:
                trans = opening - timedelta(days=int(self._rng.integers(1, 30)))  # before opening

            rec = {
                "store_key": store["store_key"],
                "biz_id": store_biz[store["store_key"]],
                "trans_date": trans,
                "amount": amount,
            }
            sales_rows.append(rec)
            if self._rng.random() < 0.03:
                sales_rows.append(dict(rec))  # duplicate record

        store_df = pd.DataFrame(store_rows, columns=self.STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])

        sales_df = pd.DataFrame(sales_rows, columns=self.SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"])
        sales_df["store_key"] = sales_df["store_key"].astype(int)

        warehouse_df = warehouse_df[self.WAREHOUSE_COLUMNS]
        return store_df, sales_df, warehouse_df
