"""Simulated multi-source data generation for high-value retail store analytics."""

import random
from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRAND_NAMES = ["Luxe Maison", "Aurora Atelier", "Velvet Avenue", "Crown Boutique", None]
    PRIVATE_DOMAIN_TYPES = ["Mall", "Street", "Online"]
    REGIONS = {
        "East": ["Shanghai", "Hangzhou"],
        "North": ["Beijing", "Tianjin"],
        "South": ["Shenzhen", "Guangzhou"],
    }
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]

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
        self._rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_store_table(int(num_stores))
        warehouse_df = self._generate_warehouse_table()
        sales_df = self._generate_sales_table(store_df, int(num_sales))
        return store_df, sales_df, warehouse_df

    def _generate_store_table(self, num_stores):
        today = pd.Timestamp(datetime.now().date())
        rows = []
        for i in range(num_stores):
            region = self._rng.choice(list(self.REGIONS.keys()))
            city = self._rng.choice(self.REGIONS[region])
            # Roughly two of every three stores are high-value; store 1 is always high-value.
            a_value_type = "High Value" if i % 3 != 2 else "Normal Value"
            opening_offset = self._rng.randint(400, 365 * 5)
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": self._rng.choice(self.BRAND_NAMES),
                    "org_path": f"China/{region}/{city}/S{i + 1:04d}",
                    "private_domain_type": self._rng.choice(self.PRIVATE_DOMAIN_TYPES),
                    "a_value_type": a_value_type,
                    "opening_date": today - pd.Timedelta(days=opening_offset),
                }
            )
        df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouse_table(self):
        rows = [
            {"biz_id": biz_id, "git_repo": f"wh-repo-{idx:02d}"}
            for idx, biz_id in enumerate(self.BIZ_IDS, start=1)
        ]
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def _generate_sales_table(self, store_df, num_sales):
        today = pd.Timestamp(datetime.now().date())
        store_rows = store_df.to_dict("records")

        # Reserve a few slots for duplicated records so that total rows stay near num_sales.
        num_duplicates = min(num_sales // 30, num_sales) if num_sales > 0 else 0
        base_count = num_sales - num_duplicates

        records = []
        for _ in range(base_count):
            store = self._rng.choice(store_rows)
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 1)

            if self._rng.random() < 0.03:
                # Outlier: transaction before the store opening date.
                trans_date = opening - pd.Timedelta(days=self._rng.randint(1, 60))
            else:
                trans_date = opening + pd.Timedelta(days=self._rng.randint(0, span))

            amount = round(self._rng.uniform(50.0, 3000.0), 2)
            roll = self._rng.random()
            if roll < 0.05:
                amount = np.nan  # NULL amount
            elif roll < 0.08:
                amount = self._rng.choice([0.0, -round(self._rng.uniform(1.0, 100.0), 2)])

            records.append(
                {
                    "trans_date": trans_date.normalize(),
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": self._rng.choice(self.BIZ_IDS),
                }
            )

        for _ in range(num_duplicates):
            if records:
                records.append(dict(self._rng.choice(records)))

        df = pd.DataFrame(records, columns=self.SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
