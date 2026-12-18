"""Simulated multi-source data generator for high-value store analytics."""

import random
from datetime import datetime, timedelta

import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Avenue",
        "Maison Prime",
        "Aurora Boutique",
        "Crown Atelier",
        "Velvet Row",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Headquarters Direct",
        "Regional Focus",
        "Franchise Partner",
    ]
    NON_HIGH_VALUE_TYPES = ["Standard Value", "Regular"]
    BIZ_IDS = [f"BIZ{i:03d}" for i in range(1, 7)]
    REPOS = ["wh-east-core", "wh-north-core", "wh-south-core"]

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

    def __init__(self, seed=42):
        self.random = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        store_df = self._generate_stores(int(num_stores))
        sales_df = self._generate_sales(store_df, int(num_sales))
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    def _today(self):
        now = datetime.now()
        return datetime(now.year, now.month, now.day)

    def _generate_stores(self, num_stores):
        today = self._today()
        rows = []
        for i in range(num_stores):
            is_high = i % 2 == 0
            domain = self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)]
            brand = None if i % 10 == 9 else self.random.choice(self.BRANDS)
            opening = today - timedelta(days=self.random.randint(400, 1000))
            rows.append(
                {
                    "store_key": i + 1,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self.random.choice(self.ORG_PATHS),
                    "private_domain_type": domain,
                    "a_value_type": "High Value"
                    if is_high
                    else self.random.choice(self.NON_HIGH_VALUE_TYPES),
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=self.STORE_COLUMNS)

    def _generate_sales(self, store_df, num_sales):
        today = self._today()
        stores = store_df.to_dict("records")
        rows = []
        if not stores:
            return pd.DataFrame(rows, columns=self.SALES_COLUMNS)

        while len(rows) < num_sales:
            store = self.random.choice(stores)
            opening = pd.Timestamp(store["opening_date"]).to_pydatetime()
            span = max(1, (today - opening).days)
            trans_date = opening + timedelta(days=self.random.randint(0, min(span, 730)))
            amount = round(self.random.uniform(50.0, 5000.0), 2)

            r = self.random.random()
            if r < 0.02:
                amount = None  # missing amount
            elif r < 0.05:
                amount = self.random.choice([0.0, -round(amount, 2)])  # non-positive
            elif r < 0.08:
                trans_date = opening - timedelta(days=self.random.randint(1, 30))  # before opening

            row = {
                "trans_date": trans_date,
                "store_key": store["store_key"],
                "amount": amount,
                "biz_id": self.random.choice(self.BIZ_IDS),
            }
            rows.append(row)

            if self.random.random() < 0.03 and len(rows) < num_sales:
                rows.append(dict(row))  # duplicate record

        return pd.DataFrame(rows, columns=self.SALES_COLUMNS)

    def _generate_warehouses(self):
        rows = [
            {"biz_id": biz, "git_repo": self.REPOS[i % len(self.REPOS)]}
            for i, biz in enumerate(self.BIZ_IDS)
        ]
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)
