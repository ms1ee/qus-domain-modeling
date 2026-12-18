"""Simulated multi-source data generation for high-value retail store analytics."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Atelier",
    "Maison Orient",
    "Aurum Living",
    "Velvet Crest",
    "Noble Grove",
    "Prime Lumiere",
]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
WAREHOUSE_COUNT = 5
SALES_WINDOW_DAYS = 730
MIN_OPENING_DAYS_BACK = 800
MAX_OPENING_DAYS_BACK = 2000


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        now = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

        store_df = self._generate_stores(num_stores, now)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, now)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, now):
        records = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one clean high-value store in every simulation.
                value_type = "High"
                private_domain = "Headquarters Direct"
                brand = BRANDS[0]
            else:
                roll = self.rng.random()
                if roll < 0.6:
                    value_type = "High"
                else:
                    value_type = str(self.rng.choice(["Medium", "Low"]))
                private_domain = str(self.rng.choice(PRIVATE_DOMAIN_TYPES))
                brand = str(self.rng.choice(BRANDS))
                if self.rng.random() < 0.05:
                    brand = None  # simulate missing brand names

            days_back = int(self.rng.integers(MIN_OPENING_DAYS_BACK, MAX_OPENING_DAYS_BACK + 1))
            opening = pd.Timestamp(now - timedelta(days=days_back))
            records.append({
                "store_key": f"SK{i + 1:05d}",
                "store_id": f"ST{i + 1:04d}",
                "brand_name": brand,
                "org_path": f"Region {chr(65 + i % 4)}/District {i % 3 + 1}/Store {i + 1}",
                "private_domain_type": private_domain,
                "a_value_type": value_type,
                "opening_date": opening,
            })
        return pd.DataFrame(records, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])

    def _generate_warehouses(self):
        records = [
            {"biz_id": f"BZ{k + 1:02d}", "git_repo": f"git-warehouse-{k + 1:02d}"}
            for k in range(WAREHOUSE_COUNT)
        ]
        return pd.DataFrame(records, columns=["biz_id", "git_repo"])

    def _generate_sales(self, store_df, warehouse_df, num_sales, now):
        store_rows = store_df.to_dict("records")
        biz_ids = warehouse_df["biz_id"].tolist()
        n = len(store_rows)
        records = []

        for i in range(num_sales):
            # First rows cycle through all stores so every store has activity.
            store = store_rows[i] if i < n else store_rows[int(self.rng.integers(n))]
            days = int(self.rng.integers(0, SALES_WINDOW_DAYS + 1))
            trans_date = pd.Timestamp(now - timedelta(days=days)).normalize()
            amount = round(float(self.rng.lognormal(mean=9.0, sigma=0.8)), 2)
            biz_id = biz_ids[int(self.rng.integers(len(biz_ids)))]
            records.append({
                "trans_date": trans_date,
                "store_key": store["store_key"],
                "store_id": store["store_id"],
                "amount": amount,
                "biz_id": biz_id,
            })

        # Inject dirty records only into larger datasets, never into the first store rows.
        if num_sales >= 20:
            for i in range(n, num_sales):
                roll = self.rng.random()
                if roll < 0.03:
                    records[i]["amount"] = None
                elif roll < 0.06:
                    records[i]["amount"] = -abs(float(records[i]["amount"] or 0.0)) - 1.0
                elif roll < 0.09:
                    j = int(self.rng.integers(i))
                    records.append(dict(records[j]))

        return pd.DataFrame(records, columns=[
            "trans_date", "store_key", "store_id", "amount", "biz_id",
        ])
