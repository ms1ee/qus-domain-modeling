"""Simulated multi-source data generator for the high-value store analytics tool."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewels",
        "Maison Verre",
        "Noble Timepiece",
        "Velvet Boutique",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
        "HQ/Central/Wuhan",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    VALUE_TYPES = ["High Value", "Standard Value"]
    VALUE_TYPE_PROBS = [0.6, 0.4]
    MAX_WAREHOUSES = 5

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 1:
            raise ValueError("num_sales must be at least 1")

        now = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, now)
        warehouse_df = self._generate_warehouses(max(1, min(self.MAX_WAREHOUSES, num_stores)))
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, now)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, now):
        rows = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one store satisfies the high-value filter.
                value_type = "High Value"
                domain = "Headquarters Direct"
            else:
                value_type = str(self.rng.choice(self.VALUE_TYPES, p=self.VALUE_TYPE_PROBS))
                domain = str(self.rng.choice(self.PRIVATE_DOMAIN_TYPES))
            brand = str(self.rng.choice(self.BRANDS))
            if self.rng.random() < 0.08:
                brand = None  # missing brand, to be filled during cleansing
            days_open = int(self.rng.integers(180, 1500))
            rows.append(
                {
                    "store_key": 1000 + i,
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": str(self.rng.choice(self.ORG_PATHS)),
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": now - pd.Timedelta(days=days_open),
                }
            )
        return pd.DataFrame(rows)

    def _generate_warehouses(self, count):
        rows = []
        for j in range(count):
            rows.append({"biz_id": f"BG{j + 1:02d}", "git_repo": f"wh-{j + 1:03d}"})
        return pd.DataFrame(rows)

    def _generate_sales(self, store_df, warehouse_df, num_sales, now):
        store_keys = store_df["store_key"].tolist()
        openings = store_df["opening_date"].tolist()
        biz_ids = [str(b) for b in warehouse_df["biz_id"].tolist()]
        num_store_rows = len(store_keys)

        records = []
        for i in range(num_sales):
            idx = 0 if i == 0 else int(self.rng.integers(0, num_store_rows))
            opening = pd.Timestamp(openings[idx])
            span = max(1, (now - opening).days - 1)
            trans_date = opening + pd.Timedelta(days=int(self.rng.integers(0, span)))
            amount = round(float(self.rng.uniform(50, 3000)), 2)

            roll = self.rng.random()
            if roll < 0.03:
                amount = None  # NULL amount
            elif roll < 0.06:
                amount = float(self.rng.choice([0.0, -10.0]))  # invalid amount

            if self.rng.random() < 0.03:
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 30)))  # before opening

            record = {
                "trans_date": trans_date,
                "store_key": store_keys[idx],
                "amount": amount,
                "biz_id": str(self.rng.choice(biz_ids)),
            }
            records.append(record)
            if self.rng.random() < 0.05:
                records.append(dict(record))  # duplicate record

        return pd.DataFrame(records)
