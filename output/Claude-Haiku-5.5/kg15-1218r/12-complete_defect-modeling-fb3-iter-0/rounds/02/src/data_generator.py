"""Simulated multi-source data generator for high-value retail store analytics."""

import random

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    BRAND_POOL = [
        "Luxora",
        "Maison Aurelle",
        "Prestige Lane",
        "Gemstone House",
        "Velvet Oak",
        "Crystal Atelier",
        None,
        "",
    ]
    ORG_PATHS = [
        "East/Shanghai/Downtown",
        "East/Hangzhou/West Lake",
        "North/Beijing/Chaoyang",
        "South/Shenzhen/Nanshan",
        "West/Chengdu/Jinjiang",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "WeChat Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "App Membership",
    ]
    VALUE_TYPES = ["High Value", "Standard Value", "Low Value"]
    VALUE_TYPE_PROBS = [0.5, 0.3, 0.2]

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)
        self._py_rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp.today().normalize()
        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses(num_stores)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        store_keys = [f"SK{i:05d}" for i in range(1, num_stores + 1)]
        store_ids = [f"S{i:05d}" for i in range(1, num_stores + 1)]
        value_types = list(
            self._rng.choice(self.VALUE_TYPES, size=num_stores, p=self.VALUE_TYPE_PROBS)
        )
        if "High Value" not in value_types:
            value_types[0] = "High Value"
        brands = [self._py_rng.choice(self.BRAND_POOL) for _ in range(num_stores)]
        org_paths = [self._py_rng.choice(self.ORG_PATHS) for _ in range(num_stores)]
        domain_types = [
            self._py_rng.choice(self.PRIVATE_DOMAIN_TYPES) for _ in range(num_stores)
        ]
        offsets = self._rng.integers(730, 1826, size=num_stores)
        opening_dates = [today - pd.Timedelta(days=int(d)) for d in offsets]

        return pd.DataFrame(
            {
                "store_key": store_keys,
                "store_id": store_ids,
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": domain_types,
                "a_value_type": value_types,
                "opening_date": pd.to_datetime(opening_dates),
            }
        )

    def _generate_warehouses(self, num_stores):
        num_wh = max(1, min(8, (num_stores + 1) // 2))
        return pd.DataFrame(
            {
                "biz_id": [f"BIZ{i:03d}" for i in range(1, num_wh + 1)],
                "git_repo": [f"WH-{i:03d}" for i in range(1, num_wh + 1)],
            }
        )

    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        store_list = list(
            zip(
                store_df["store_key"].tolist(),
                pd.to_datetime(store_df["opening_date"]).tolist(),
                store_df["a_value_type"].tolist(),
            )
        )
        biz_ids = warehouse_df["biz_id"].tolist()
        high_idx = [i for i, (_, _, t) in enumerate(store_list) if t == "High Value"]

        # Guarantee at least one clean transaction for each high-value store (as far as possible)
        plan = [(i, True) for i in high_idx[:num_sales]]
        while len(plan) < num_sales:
            plan.append((self._py_rng.randrange(len(store_list)), False))

        records = []
        for idx, guaranteed in plan:
            key, opening, _ = store_list[idx]
            span = max(0, (today - opening).days)
            offset = self._py_rng.randint(0, span)
            trans_date = opening + pd.Timedelta(days=offset)
            if guaranteed:
                amount = round(self._py_rng.uniform(100.0, 5000.0), 2)
            else:
                r = self._py_rng.random()
                if r < 0.03:
                    amount = None  # NULL amount
                elif r < 0.05:
                    amount = round(-self._py_rng.uniform(0.0, 100.0), 2)  # abnormal amount
                else:
                    amount = round(self._py_rng.uniform(100.0, 5000.0), 2)
                if self._py_rng.random() < 0.03:
                    # abnormal date earlier than opening
                    trans_date = opening - pd.Timedelta(days=self._py_rng.randint(1, 30))

            record = {
                "trans_date": trans_date,
                "store_key": key,
                "amount": amount,
                "biz_id": self._py_rng.choice(biz_ids),
            }
            records.append(record)
            if not guaranteed and self._py_rng.random() < 0.02:
                records.append(dict(record))  # duplicate row for deduplication

        sales_df = pd.DataFrame(
            records, columns=["trans_date", "store_key", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df.reset_index(drop=True)
