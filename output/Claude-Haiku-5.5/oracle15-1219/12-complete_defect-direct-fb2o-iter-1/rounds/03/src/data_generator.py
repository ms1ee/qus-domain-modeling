"""Simulated multi-source data generation for high-value retail store analytics."""
from __future__ import annotations

from typing import Tuple

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]
    BRANDS = ["Luxora", "Aurelia", "Maison Vero", "Noble Thread", "Crystal Lane"]
    ORG_PATHS = [
        "Greater China/East/Shanghai/Flagship",
        "Greater China/North/Beijing/Mall",
        "Greater China/South/Shenzhen/Outlet",
        "Greater China/West/Chengdu/Mall",
        "Greater China/Central/Wuhan/Boutique",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Membership",
        "Mini Program",
        "Community Group",
        "Enterprise WeChat",
    ]
    VALUE_TYPES = ["High Value", "Standard Value", "Low Value"]

    def __init__(self, seed: int = 42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(
        self, num_stores: int = 10, num_sales: int = 100
    ) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        rng = self.rng
        now = pd.Timestamp.now().normalize()

        # ---------------- store dimension ----------------
        store_rows = []
        store_info = []
        for i in range(num_stores):
            store_key = i + 1
            store_id = f"S{store_key:04d}"
            is_high = (i % 3 == 0)  # guarantees at least one high-value store
            if is_high:
                value_type = "High Value"
            else:
                value_type = str(rng.choice(self.VALUE_TYPES[1:]))
            brand = None if rng.random() < 0.2 else self.BRANDS[i % len(self.BRANDS)]
            org_path = self.ORG_PATHS[i % len(self.ORG_PATHS)]
            private_type = self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)]
            opening_days = int(rng.integers(365 * 2, 365 * 6))
            opening_date = now - pd.Timedelta(days=opening_days)
            biz_id = self.BIZ_IDS[i % len(self.BIZ_IDS)]

            store_rows.append({
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_type,
                "a_value_type": value_type,
                "opening_date": opening_date,
            })
            store_info.append({
                "store_key": store_key,
                "store_id": store_id,
                "opening_date": opening_date,
                "biz_id": biz_id,
            })

        store_df = pd.DataFrame(store_rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])

        # ---------------- sales detail ----------------
        records = []
        for j in range(num_sales):
            # Round-robin first so every store has at least one clean sale.
            idx = j if j < num_stores else int(rng.integers(0, num_stores))
            info = store_info[idx]
            opening = info["opening_date"]
            span_days = max((now - opening).days, 1)
            offset = int(rng.integers(0, span_days))
            trans_date = opening + pd.Timedelta(days=offset)
            amount = round(float(rng.uniform(50, 5000)), 2)

            # Inject abnormal data only into non-guaranteed records.
            if j >= num_stores:
                r = rng.random()
                if r < 0.04:
                    amount = None  # NULL amount
                elif r < 0.08:
                    amount = -abs(amount)  # negative amount
                elif r < 0.12:
                    amount = 0.0  # zero amount
                elif r < 0.16:
                    trans_date = opening - pd.Timedelta(days=int(rng.integers(1, 60)))

            records.append({
                "trans_date": trans_date,
                "store_key": info["store_key"],
                "store_id": info["store_id"],
                "amount": amount,
                "biz_id": info["biz_id"],
            })

        # Inject exact duplicates to exercise deduplication.
        n_dup = max(1, int(round(num_sales * 0.05)))
        for _ in range(n_dup):
            src = records[int(rng.integers(0, len(records)))]
            records.append(dict(src))

        sales_df = pd.DataFrame(records, columns=[
            "trans_date", "store_key", "store_id", "amount", "biz_id",
        ])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = sales_df["amount"].astype(float)
        sales_df = sales_df.sample(frac=1, random_state=self.seed).reset_index(drop=True)

        # ---------------- warehouse information ----------------
        warehouse_df = pd.DataFrame({
            "biz_id": self.BIZ_IDS,
            "git_repo": [f"WH-{biz}" for biz in self.BIZ_IDS],
        })

        return store_df, sales_df, warehouse_df
