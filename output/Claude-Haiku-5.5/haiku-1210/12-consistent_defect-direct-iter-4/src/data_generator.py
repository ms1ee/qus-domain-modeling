"""Simulated multi-source data generator for the high-value store analytics tool."""

import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxora",
        "Aurelle",
        "Maison Verde",
        "Prisma",
        "Noble Lane",
        "Orchid & Co",
    ]
    ORG_PATHS = [
        "Global/East/Shanghai",
        "Global/East/Hangzhou",
        "Global/West/Chengdu",
        "Global/North/Beijing",
        "Global/South/Shenzhen",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Headquarters Direct",
        "Regional Focus",
        "Franchise Partner",
        "Online Only",
    ]
    ALLOWED_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
    OTHER_VALUE_TYPES = ["Medium", "Low"]
    REPOS = ["git-repo-alpha", "git-repo-beta", "git-repo-gamma"]
    NUM_WAREHOUSES = 5
    SALES_WINDOW_DAYS = 730

    def __init__(self, seed=42):
        self.np_rng = np.random.default_rng(seed)
        self.py_rng = random.Random(seed)
        self.today = pd.Timestamp(datetime.now().date())

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df).

        num_stores: number of stores in the store dimension table.
        num_sales: number of sales transactions generated per store.
        """
        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, int(num_sales))
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        rows = []
        for i in range(num_stores):
            is_high = (i % 2 == 0)
            if is_high:
                a_value_type = "High"
                private_domain = self.ALLOWED_DOMAIN_TYPES[(i // 2) % len(self.ALLOWED_DOMAIN_TYPES)]
            else:
                a_value_type = self.py_rng.choice(self.OTHER_VALUE_TYPES)
                private_domain = self.py_rng.choice(self.PRIVATE_DOMAIN_TYPES)

            brand = None if self.py_rng.random() < 0.15 else self.py_rng.choice(self.BRANDS)
            opening_offset = int(self.np_rng.integers(800, 1000))
            opening_date = self.today - pd.Timedelta(days=opening_offset)

            rows.append(
                {
                    "store_key": 1000 + i,
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": self.py_rng.choice(self.ORG_PATHS),
                    "private_domain_type": private_domain,
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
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
        for i in range(1, self.NUM_WAREHOUSES + 1):
            rows.append(
                {
                    "biz_id": f"BG{i:03d}",
                    "git_repo": self.REPOS[(i - 1) % len(self.REPOS)],
                }
            )
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        window_start = self.today - pd.Timedelta(days=self.SALES_WINDOW_DAYS)
        span_days = self.SALES_WINDOW_DAYS - 1  # last transaction is yesterday
        biz_ids = warehouse_df["biz_id"].tolist()

        rows = []
        for _, store in store_df.iterrows():
            opening = store["opening_date"]
            offsets = self.np_rng.integers(0, span_days + 1, size=num_sales)
            amounts = np.round(self.np_rng.uniform(200.0, 5000.0, size=num_sales), 2)
            for off, amt in zip(offsets, amounts):
                rows.append(
                    {
                        "trans_date": window_start + pd.Timedelta(days=int(off)),
                        "store_key": int(store["store_key"]),
                        "amount": float(amt),
                        "biz_id": self.py_rng.choice(biz_ids),
                    }
                )
            # One transaction before the store opening date (outlier to be removed)
            rows.append(
                {
                    "trans_date": opening - pd.Timedelta(days=10),
                    "store_key": int(store["store_key"]),
                    "amount": float(np.round(self.np_rng.uniform(200.0, 5000.0), 2)),
                    "biz_id": self.py_rng.choice(biz_ids),
                }
            )

        # Inject data quality issues: NULL amounts, non-positive amounts, duplicates
        extra_rows = []
        for row in rows:
            r = self.py_rng.random()
            if r < 0.04:
                row["amount"] = np.nan
            elif r < 0.07:
                row["amount"] = float(self.py_rng.choice([0.0, -50.0]))
            elif r < 0.09:
                extra_rows.append(dict(row))  # exact duplicate record
        rows.extend(extra_rows)

        sales_df = pd.DataFrame(
            rows, columns=["trans_date", "store_key", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df = sales_df.sample(frac=1.0, random_state=self.py_rng.randint(0, 10**6)).reset_index(drop=True)
        return sales_df
