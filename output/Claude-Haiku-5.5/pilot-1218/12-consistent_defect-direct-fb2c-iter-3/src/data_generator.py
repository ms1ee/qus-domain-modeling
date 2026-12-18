"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from datetime import datetime, timedelta

import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewels",
        "Noble Watch Co",
        "Velvet Tailor",
        "Crown Leather",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Guangzhou",
        "HQ/West/Chengdu",
    ]
    DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
    WAREHOUSES = ["wh-east-01", "wh-north-02", "wh-south-03", "wh-west-04", "wh-central-05"]

    OPENING_START = datetime(2018, 1, 1)
    OPENING_SPAN_DAYS = 900
    SALES_START = datetime(2022, 1, 1)

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, int(num_sales))
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            store_id = f"S{1000 + i}"
            brand = None if self.rng.random() < 0.1 else self.rng.choice(self.BRANDS)
            org_path = self.rng.choice(self.ORG_PATHS)
            if i % 3 == 0:
                domain = "Headquarters Direct"
            elif i % 3 == 1:
                domain = "Regional Focus"
            else:
                domain = self.rng.choice(self.DOMAIN_TYPES)
            is_high = i < 2 or i % 2 == 0
            a_value_type = "High Value" if is_high else "Standard Value"
            opening = self.OPENING_START + timedelta(
                days=self.rng.randint(0, self.OPENING_SPAN_DAYS)
            )
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain,
                    "a_value_type": a_value_type,
                    "opening_date": pd.Timestamp(opening),
                }
            )
        columns = [
            "store_key",
            "store_id",
            "brand_name",
            "org_path",
            "private_domain_type",
            "a_value_type",
            "opening_date",
        ]
        return pd.DataFrame(rows, columns=columns)

    def _generate_warehouses(self):
        return pd.DataFrame({"biz_id": self.BIZ_IDS, "git_repo": self.WAREHOUSES})

    def _generate_sales(self, store_df, num_sales):
        end = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        rows = []
        if store_df.empty:
            return pd.DataFrame(columns=["trans_date", "store_key", "amount", "biz_id"])

        store_records = store_df.to_dict("records")
        for _ in range(num_sales):
            store = store_records[self.rng.randrange(len(store_records))]
            opening = store["opening_date"].to_pydatetime()
            start = max(opening, self.SALES_START)
            if start >= end:
                start = opening
            span = max((end - start).days, 0)
            trans_date = start + timedelta(days=self.rng.randint(0, span))

            # Simulated pre-opening (abnormal) transactions
            if self.rng.random() < 0.03:
                trans_date = opening - timedelta(days=self.rng.randint(1, 200))

            # Simulated missing / abnormal amounts
            r = self.rng.random()
            if r < 0.03:
                amount = None
            elif r < 0.06:
                amount = -round(self.rng.uniform(1, 500), 2)
            elif r < 0.08:
                amount = 0.0
            else:
                amount = round(self.rng.uniform(50, 5000), 2)

            row = {
                "trans_date": pd.Timestamp(trans_date),
                "store_key": store["store_key"],
                "amount": amount,
                "biz_id": self.rng.choice(self.BIZ_IDS),
            }
            rows.append(row)

            # Simulated duplicate records
            if self.rng.random() < 0.05:
                rows.append(dict(row))

        return pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])
