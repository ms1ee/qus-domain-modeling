"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from datetime import datetime, timedelta

import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Maison Orchid",
        "Aurum Boutique",
        "Velvet Crest",
        "Noble Thread",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai/Zone-A",
        "HQ/East/Nanjing/Zone-B",
        "HQ/South/Shenzhen/Zone-C",
        "HQ/North/Beijing/Zone-D",
        "HQ/West/Chengdu/Zone-E",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Headquarters Direct",
        "Regional Focus",
        "Franchise Partner",
        "Third-Party Channel",
    ]
    VALID_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
    VALUE_TYPES = ["High", "Medium", "Low"]
    # (biz_id, git_repo) pairs of the warehouse information table
    BUSINESS_GROUPS = [
        ("BG01", "wh-east-01"),
        ("BG02", "wh-south-02"),
        ("BG03", "wh-north-03"),
        ("BG04", "wh-west-04"),
    ]

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = random.Random(seed)

    def generate_all_data(self, num_stores=50, num_sales=5000):
        """
        Generate simulated tables.

        Returns:
            (store_df, sales_df, warehouse_df)
            store_df: store_key, store_id, brand_name, org_path, private_domain_type,
                      a_value_type, opening_date
            sales_df: store_key, biz_id, trans_date, amount
            warehouse_df: biz_id, git_repo
        """
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

        store_rows = []
        store_biz = []
        store_base = []
        for i in range(num_stores):
            if i == 0:
                a_value = "High"
                domain = "Headquarters Direct"
            elif self.rng.random() < 0.6:
                a_value = "High"
                domain = self.rng.choice(self.VALID_PRIVATE_DOMAIN_TYPES)
            else:
                a_value = self.rng.choice(self.VALUE_TYPES)
                domain = self.rng.choice(self.PRIVATE_DOMAIN_TYPES)

            brand = None if self.rng.random() < 0.05 else self.rng.choice(self.BRANDS)
            opening = today - timedelta(days=self.rng.randint(730, 1825))

            store_rows.append({
                "store_key": f"SK{i + 1:04d}",
                "store_id": f"S{i + 1:04d}",
                "brand_name": brand,
                "org_path": self.rng.choice(self.ORG_PATHS),
                "private_domain_type": domain,
                "a_value_type": a_value,
                "opening_date": opening,
            })
            store_biz.append(self.rng.choice(self.BUSINESS_GROUPS)[0])
            store_base.append(self.rng.uniform(800.0, 6000.0))

        sales_rows = []
        for _ in range(num_sales):
            idx = self.rng.randrange(num_stores)
            store = store_rows[idx]
            r = self.rng.random()
            trans = today - timedelta(days=self.rng.randint(0, 364))
            amount = round(store_base[idx] * self.rng.lognormvariate(0, 0.35), 2)

            if r < 0.03:
                amount = None  # NULL amount
            elif r < 0.06:
                amount = 0.0 if self.rng.random() < 0.5 else round(-abs(amount) * 0.1, 2)
            elif r < 0.09:
                trans = store["opening_date"] - timedelta(days=self.rng.randint(1, 60))

            row = {
                "store_key": store["store_key"],
                "biz_id": store_biz[idx],
                "trans_date": trans,
                "amount": amount,
            }
            sales_rows.append(row)

            # occasional duplicate of the composite key (biz_id + trans_date + store)
            if amount is not None and self.rng.random() < 0.05:
                dup = dict(row)
                dup["amount"] = round(amount * 0.95, 2)
                sales_rows.append(dup)

        store_df = pd.DataFrame(
            store_rows,
            columns=["store_key", "store_id", "brand_name", "org_path",
                     "private_domain_type", "a_value_type", "opening_date"],
        )
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])

        sales_df = pd.DataFrame(
            sales_rows, columns=["store_key", "biz_id", "trans_date", "amount"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")

        warehouse_df = pd.DataFrame(
            [{"biz_id": biz, "git_repo": repo} for biz, repo in self.BUSINESS_GROUPS],
            columns=["biz_id", "git_repo"],
        )

        return store_df, sales_df, warehouse_df
