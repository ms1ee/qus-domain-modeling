"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = ["Luxora", "Aurelia", "Maison Vero", "Crestline", "Velvet Oak", "Noble Thread", None]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    VALUE_TYPES = ["High Value", "Mid Value", "Low Value"]
    VALUE_WEIGHTS = [0.5, 0.3, 0.2]
    BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]
    GIT_REPOS = ["repo-east-01", "repo-east-02", "repo-north-01", "repo-south-01", "repo-west-01"]

    def __init__(self, seed=None):
        self.random = random.Random(seed)
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(2, int(num_stores))
        num_sales = max(1, int(num_sales))
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouse()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n):
        now = datetime.now()
        rows = []
        for i in range(n):
            if i == 0:
                pdt, vt = "Headquarters Direct", "High Value"
            elif i == 1:
                pdt, vt = "Regional Focus", "High Value"
            else:
                pdt = self.random.choice(self.PRIVATE_DOMAIN_TYPES)
                vt = self.random.choices(self.VALUE_TYPES, weights=self.VALUE_WEIGHTS)[0]
            opening = now - timedelta(days=self.random.randint(400, 1500))
            rows.append({
                "store_key": i + 1,
                "store_id": f"S{i + 1:04d}",
                "brand_name": self.random.choice(self.BRANDS),
                "org_path": self.random.choice(self.ORG_PATHS),
                "private_domain_type": pdt,
                "a_value_type": vt,
                "opening_date": opening.strftime("%Y-%m-%d"),
            })
        return pd.DataFrame(rows)

    def _generate_warehouse(self):
        return pd.DataFrame({
            "biz_id": list(self.BIZ_IDS),
            "git_repo": list(self.GIT_REPOS),
        })

    def _generate_sales(self, store_df, warehouse_df, n):
        now = datetime.now()
        biz_ids = warehouse_df["biz_id"].tolist()
        rows = []
        for i in range(n):
            if i < 2:
                idx = i
            else:
                idx = self.random.randrange(len(store_df))
            store = store_df.iloc[idx]
            opening = pd.Timestamp(store["opening_date"]).normalize()
            span = max(1, (now - opening).days)
            trans_date = opening + timedelta(days=self.random.randint(0, span))
            amount = float(round(self.rng.lognormal(mean=5.5, sigma=0.9), 2))

            if i >= 2:
                r = self.random.random()
                if r < 0.03:
                    amount = None  # NULL amount
                elif r < 0.05:
                    amount = -abs(amount) if self.random.random() < 0.5 else 0.0  # abnormal amount
                elif r < 0.07:
                    trans_date = opening - timedelta(days=self.random.randint(1, 60))  # before opening

            rows.append({
                "trans_date": pd.Timestamp(trans_date).normalize(),
                "store_key": int(store["store_key"]),
                "amount": amount,
                "biz_id": self.random.choice(biz_ids),
            })

        df = pd.DataFrame(rows)
        dup_count = max(1, int(n * 0.03))
        duplicates = df.sample(n=min(dup_count, len(df)))
        df = pd.concat([df, duplicates], ignore_index=True)
        df = df.sample(frac=1).reset_index(drop=True)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        return df
