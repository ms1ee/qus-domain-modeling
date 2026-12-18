import random
from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = ["Luxe Atelier", "Aurora Jewelry", "Velvet Home", "Noble Timepiece", "Crest Boutique"]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    ORG_PATHS = [
        "East China/Shanghai/Region-A",
        "North China/Beijing/Region-B",
        "South China/Shenzhen/Region-C",
        "West China/Chengdu/Region-D",
    ]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003"]
    GIT_REPOS = ["wh-east-repo", "wh-north-repo", "wh-south-repo"]

    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        now = pd.Timestamp(datetime.now()).normalize()
        store_rows = []
        for i in range(num_stores):
            brand = None if i % 4 == 1 else self.rng.choice(self.BRANDS)
            a_value = "High" if i % 2 == 0 else self.rng.choice(["Medium", "Low"])
            private_domain = self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)]
            opening = now - pd.Timedelta(days=self.rng.randint(400, 1000))
            store_rows.append({
                "store_key": f"SK{i + 1:05d}",
                "store_id": f"S{i + 1:04d}",
                "brand_name": brand,
                "org_path": self.ORG_PATHS[i % len(self.ORG_PATHS)],
                "private_domain_type": private_domain,
                "a_value_type": a_value,
                "opening_date": opening,
            })
        store_df = pd.DataFrame(store_rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])

        sales_rows = []
        for i in range(num_sales):
            st = store_rows[i % num_stores]
            opening = st["opening_date"]
            span = max((now - opening).days, 1)
            trans = opening + pd.Timedelta(days=self.rng.randint(0, span))
            if i % 17 == 5:
                # Transaction before store opening: outlier to be removed
                trans = opening - pd.Timedelta(days=self.rng.randint(1, 30))
            amount = round(self.rng.uniform(50, 3000), 2)
            if i % 19 == 7:
                # Non-positive amount: outlier to be removed
                amount = -abs(amount)
            if i % 23 == 11:
                # Missing amount: to be removed
                amount = None
            row = {
                "trans_date": trans.normalize(),
                "store_key": st["store_key"],
                "store_id": st["store_id"],
                "amount": amount,
                "biz_id": self.BIZ_IDS[i % len(self.BIZ_IDS)],
            }
            sales_rows.append(row)
            if i % 29 == 3:
                # Duplicate record for the composite-key deduplication step
                sales_rows.append(dict(row))

        sales_df = pd.DataFrame(sales_rows, columns=[
            "trans_date", "store_key", "store_id", "amount", "biz_id",
        ])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")

        warehouse_df = pd.DataFrame({
            "biz_id": self.BIZ_IDS,
            "git_repo": self.GIT_REPOS,
        })
        return store_df, sales_df, warehouse_df
