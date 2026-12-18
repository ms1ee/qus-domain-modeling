"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewelry",
    "Velvet Timepiece",
    "Noble Leather",
    "Crystal Parfum",
    "Silk Route",
]
REGIONS = {
    "East China": ["Shanghai", "Hangzhou"],
    "North China": ["Beijing", "Tianjin"],
    "South China": ["Shenzhen", "Guangzhou"],
    "West China": ["Chengdu", "Xi'an"],
}
PRIVATE_DOMAIN_TYPES = [
    "Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "Community Group",
    "Livestream Room",
]
# Private domain types that qualify a store for analysis (kept in sync with data_processor)
RELEVANT_PRIVATE_DOMAIN_TYPES = [
    "Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "Community Group",
    "Livestream Room",
]
A_VALUE_TYPES = ["High Value", "Medium Value", "Low Value"]
A_VALUE_WEIGHTS = [0.4, 0.35, 0.25]
BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
STORE_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path",
    "private_domain_type", "a_value_type", "opening_date",
]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores < 0 or num_sales < 0:
            raise ValueError("num_stores and num_sales must be non-negative integers")
        rng = self._rng
        today = pd.Timestamp(datetime.now().date())

        # ---- store dimension table ----
        store_rows = []
        for i in range(num_stores):
            key = i + 1
            if i < 2:
                # Guarantee at least a couple of qualifying high-value stores
                a_type = "High Value"
                pdt = RELEVANT_PRIVATE_DOMAIN_TYPES[i % len(RELEVANT_PRIVATE_DOMAIN_TYPES)]
            else:
                a_type = str(rng.choice(A_VALUE_TYPES, p=A_VALUE_WEIGHTS))
                pdt = str(rng.choice(PRIVATE_DOMAIN_TYPES))
            brand = None if rng.random() < 0.1 else str(rng.choice(BRAND_NAMES))
            region = str(rng.choice(list(REGIONS.keys())))
            city = str(rng.choice(REGIONS[region]))
            org_path = (
                f"{region}/{city}/Region-{int(rng.integers(1, 6))}/"
                f"Group-{chr(65 + int(rng.integers(0, 4)))}"
            )
            opening = today - pd.Timedelta(days=int(rng.integers(800, 1501)))
            store_rows.append({
                "store_key": key,
                "store_id": f"S{key:05d}",
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": pdt,
                "a_value_type": a_type,
                "opening_date": opening,
            })
        store_df = pd.DataFrame(store_rows, columns=STORE_COLUMNS)

        # ---- warehouse information table ----
        warehouse_df = pd.DataFrame({
            "biz_id": BIZ_IDS,
            "git_repo": [f"wh-{b.lower()}-repo" for b in BIZ_IDS],
        }, columns=WAREHOUSE_COLUMNS)

        # ---- sales detail table ----
        if num_stores == 0 or num_sales == 0:
            sales_df = pd.DataFrame(columns=SALES_COLUMNS)
            sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
            return store_df, sales_df, warehouse_df

        openings = dict(zip(store_df["store_key"], store_df["opening_date"]))
        all_keys = list(store_df["store_key"])
        guard_keys = [
            r["store_key"] for r in store_rows
            if r["a_value_type"] == "High Value"
            and r["private_domain_type"] in RELEVANT_PRIVATE_DOMAIN_TYPES
        ][:num_sales]
        n_guard = len(guard_keys)

        sales_rows = []
        for i in range(num_sales):
            if i < n_guard:
                # Clean guaranteed rows for qualifying stores
                sk = guard_keys[i]
                opening = openings[sk]
                span = max(1, (today - opening).days)
                trans = opening + pd.Timedelta(days=int(rng.integers(0, span)))
                amount = round(float(rng.uniform(50, 1500)), 2)
                biz = BIZ_IDS[int(rng.integers(0, len(BIZ_IDS)))]
            else:
                sk = int(all_keys[int(rng.integers(0, len(all_keys)))])
                opening = openings[sk]
                span = max(1, (today - opening).days)
                trans = opening + pd.Timedelta(days=int(rng.integers(0, span)))
                amount = round(float(rng.uniform(50, 1500)), 2)
                biz = BIZ_IDS[int(rng.integers(0, len(BIZ_IDS)))]
                r = rng.random()
                if r < 0.05:
                    amount = None                       # NULL amount
                elif r < 0.08:
                    amount = -abs(amount)               # non-positive amount
                elif r < 0.11:
                    trans = opening - pd.Timedelta(days=int(rng.integers(1, 60)))  # before opening
                if i > n_guard and rng.random() < 0.05:
                    j = int(rng.integers(n_guard, i))   # duplicate composite key
                    prev = sales_rows[j]
                    sk, biz, trans = prev["store_key"], prev["biz_id"], prev["trans_date"]
            sales_rows.append({
                "trans_date": trans,
                "store_key": int(sk),
                "amount": amount,
                "biz_id": biz,
            })
        sales_df = pd.DataFrame(sales_rows, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        return store_df, sales_df, warehouse_df
