"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Atelier",
    "Maison Orchid",
    "Aurum Boutique",
    "Velvet Crest",
    "Noble Garden",
]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]
A_VALUE_HIGH = "High"
A_VALUE_LOW = "Low"
BIZ_IDS = [f"BG{i:03d}" for i in range(1, 6)]
NUM_WAREHOUSES = len(BIZ_IDS)


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(int(num_stores), today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, int(num_sales), today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rng = self._rng
        rows = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one qualifying high-value store.
                a_value = A_VALUE_HIGH
                domain = "Headquarters Direct"
            else:
                a_value = A_VALUE_HIGH if rng.random() < 0.6 else A_VALUE_LOW
                domain = PRIVATE_DOMAIN_TYPES[int(rng.integers(len(PRIVATE_DOMAIN_TYPES)))]

            # Some brand names are left empty to exercise the cleansing logic.
            if rng.random() < 0.1:
                brand = None
            else:
                brand = BRAND_NAMES[int(rng.integers(len(BRAND_NAMES)))]

            org_path = ORG_PATHS[int(rng.integers(len(ORG_PATHS)))]
            opening_days = int(rng.integers(400, 900))
            opening = today - pd.Timedelta(days=opening_days)

            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"ST{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain,
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )

        store_df = pd.DataFrame(rows)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": BIZ_IDS,
                "git_repo": [f"wh-repo-{i + 1:02d}" for i in range(NUM_WAREHOUSES)],
            }
        )

    def _generate_sales(self, store_df, num_sales, today):
        rng = self._rng
        n_stores = len(store_df)
        rows = []
        for i in range(num_sales):
            # First pass gives every store at least one transaction.
            if i < n_stores:
                idx = i
                clean = True
            else:
                idx = int(rng.integers(n_stores))
                clean = False

            store = store_df.iloc[idx]
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 0)
            trans_date = opening + pd.Timedelta(days=int(rng.integers(0, span + 1)))
            amount = round(float(rng.uniform(50, 5000)), 2)

            if not clean:
                r = rng.random()
                if r < 0.03:
                    amount = np.nan  # NULL amount
                elif r < 0.06:
                    amount = -abs(amount) if rng.random() < 0.5 else 0.0  # invalid amount
                elif r < 0.09:
                    trans_date = opening - pd.Timedelta(days=int(rng.integers(1, 31)))  # before opening

            rows.append(
                {
                    "trans_date": pd.Timestamp(trans_date).normalize(),
                    "store_key": store["store_key"],
                    "store_id": store["store_id"],
                    "amount": amount,
                    "biz_id": BIZ_IDS[int(rng.integers(NUM_WAREHOUSES))],
                }
            )

        sales_df = pd.DataFrame(
            rows, columns=["trans_date", "store_key", "store_id", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df
