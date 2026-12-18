"""Simulated multi-source data generation for high-value store analytics."""
import random
from datetime import datetime

import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewels",
        "Maison Verre",
        "Velvet Oak",
        "Crimson Timepiece",
    ]
    REGIONS = ["East", "West", "North", "South"]
    CITIES = ["Metro A", "Metro B", "Metro C", "Metro D", "Metro E", "Metro F"]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    WAREHOUSES = [
        ("BU01", "wh-east-01"),
        ("BU02", "wh-west-02"),
        ("BU03", "wh-north-03"),
        ("BU04", "wh-south-04"),
    ]
    DATA_SPAN_DAYS = 730
    STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
    ]
    SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed=None):
        self.seed = seed
        self._rng = random.Random(seed)

    def generate_all_data(self, num_stores=10, num_sales=100):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rng = self._rng
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            store_id = f"S{store_key:04d}"
            brand = None if rng.random() < 0.1 else rng.choice(self.BRANDS)
            region = rng.choice(self.REGIONS)
            org_path = f"{region}/{rng.choice(self.CITIES)}/{store_id}"
            # First store is always a Headquarters Direct high-value store so
            # that small simulations always produce analyzable data.
            private_type = self.PRIVATE_DOMAIN_TYPES[0] if i == 0 else rng.choice(self.PRIVATE_DOMAIN_TYPES)
            a_value_type = "High Value" if (i % 2 == 0 or rng.random() < 0.4) else "Standard Value"
            opening_date = today - pd.Timedelta(days=rng.randint(400, 1500))
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_type,
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
                }
            )
        store_df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_warehouses(self):
        return pd.DataFrame(self.WAREHOUSES, columns=self.WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        rng = self._rng
        openings = {int(k): pd.Timestamp(v) for k, v in zip(store_df["store_key"], store_df["opening_date"])}
        store_keys = list(openings.keys())
        biz_ids = list(warehouse_df["biz_id"])

        records = []
        for _ in range(num_sales):
            key = rng.choice(store_keys)
            opening = openings[key]
            offset = rng.randint(0, self.DATA_SPAN_DAYS)
            trans = max(opening, today - pd.Timedelta(days=offset))
            records.append(
                {
                    "trans_date": trans,
                    "store_key": key,
                    "amount": round(rng.uniform(50, 5000), 2),
                    "biz_id": rng.choice(biz_ids),
                }
            )

        # Inject data quality issues: missing amounts, non-positive amounts,
        # transactions before the store opening date, and duplicate records.
        duplicates = []
        for rec in records:
            opening = openings[rec["store_key"]]
            roll = rng.random()
            if roll < 0.05:
                rec["amount"] = float("nan")
            elif roll < 0.09:
                rec["amount"] = rng.choice([0.0, -round(rng.uniform(1, 500), 2)])
            elif roll < 0.13:
                rec["trans_date"] = opening - pd.Timedelta(days=rng.randint(1, 60))
            if rng.random() < 0.05:
                duplicates.append(dict(rec))
        records.extend(duplicates)

        sales_df = pd.DataFrame(records, columns=self.SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce").astype(float)
        sales_df["store_key"] = sales_df["store_key"].astype(int)
        return sales_df
