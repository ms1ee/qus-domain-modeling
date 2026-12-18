"""Simulated multi-source data generator for high-value retail store analytics."""

import random

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Avenue",
        "Aurora Jewels",
        "Maison Verte",
        "Crest Couture",
        "Nova Beauty",
        "Velvet Oak",
    ]
    ORG_PATHS = [
        "North China/Beijing/Chaoyang",
        "East China/Shanghai/Huangpu",
        "South China/Shenzhen/Nanshan",
        "West China/Chengdu/Jinjiang",
        "Central China/Wuhan/Jianghan",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "WeChat Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "App Membership",
    ]
    A_VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
    BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]
    OPENING_START = pd.Timestamp("2019-01-01")
    DATA_END = pd.Timestamp("2024-12-31")

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if int(num_stores) < 1 or int(num_sales) < 1:
            raise ValueError("num_stores and num_sales must be positive integers")
        num_stores = int(num_stores)
        num_sales = int(num_sales)

        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales)
        warehouse_df = self._generate_warehouse()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        rows = []
        for i in range(num_stores):
            offset_days = self.rng.randint(0, 1800)
            opening = self.OPENING_START + pd.Timedelta(days=offset_days)
            if i == 0 or self.rng.random() < 0.5:
                a_type = "High Value"
            else:
                a_type = self.rng.choice(self.A_VALUE_TYPES[1:])
            brand = None if self.rng.random() < 0.08 else self.rng.choice(self.BRANDS)
            rows.append(
                {
                    "store_key": f"SK{i + 1:04d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self.rng.choice(self.ORG_PATHS),
                    "private_domain_type": self.rng.choice(self.PRIVATE_DOMAIN_TYPES),
                    "a_value_type": a_type,
                    "opening_date": opening,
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

    def _generate_sales(self, store_df, num_sales):
        keys = store_df["store_key"].tolist()
        openings = store_df["opening_date"].tolist()
        spans = [(self.DATA_END - op).days for op in openings]
        n = len(keys)
        rows = []
        for i in range(num_sales):
            idx = i if i < n else self.rng.randrange(n)
            trans = openings[idx] + pd.Timedelta(days=self.rng.randint(0, spans[idx]))
            amount = round(self.rng.uniform(20.0, 5000.0), 2)
            biz = self.rng.choice(self.BIZ_IDS)
            row = {
                "trans_date": trans,
                "store_key": keys[idx],
                "amount": amount,
                "biz_id": biz,
            }
            # Inject a small amount of dirty data for the cleansing stage.
            # The first record is always clean so that the pipeline has output.
            if i > 0:
                r = self.rng.random()
                if r < 0.02:
                    row["amount"] = np.nan
                elif r < 0.04:
                    row["amount"] = -amount
                elif r < 0.06:
                    row["trans_date"] = openings[idx] - pd.Timedelta(
                        days=self.rng.randint(1, 60)
                    )
            rows.append(row)
            # Occasionally duplicate a record to exercise deduplication.
            if i > 0 and self.rng.random() < 0.03:
                rows.append(dict(row))

        sales_df = pd.DataFrame(
            rows, columns=["trans_date", "store_key", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df

    def _generate_warehouse(self):
        return pd.DataFrame(
            {
                "biz_id": list(self.BIZ_IDS),
                "git_repo": [f"git-repo/{b.lower()}-warehouse" for b in self.BIZ_IDS],
            }
        )
