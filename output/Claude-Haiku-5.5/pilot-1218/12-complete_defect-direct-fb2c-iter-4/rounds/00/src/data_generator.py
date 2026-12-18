"""Simulated multi-source data generator for high-value retail store analytics."""
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

BRAND_NAMES = ["Lumiere", "Aurelia", "Maison Nord", "Velora", "Crestline", "Orion Atelier"]
ORG_PATHS = [
    "East Region/Shanghai/Flagship Mall",
    "East Region/Hangzhou/Downtown Plaza",
    "North Region/Beijing/Central Mall",
    "South Region/Shenzhen/Riverside Center",
    "West Region/Chengdu/Parkview Mall",
]
PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat", "Membership App"]
A_VALUE_TYPES_NON_HIGH = ["Normal Value", "Low Value"]
WAREHOUSE_COUNT = 5


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, n, today):
        store_key = np.arange(1, n + 1)
        store_id = [f"ST{k:04d}" for k in store_key]

        brands = self.rng.choice(BRAND_NAMES, size=n)
        missing_brand = self.rng.random(n) < 0.1
        brand_name = [None if missing_brand[i] else str(brands[i]) for i in range(n)]

        is_high = self.rng.random(n) < 0.5
        is_high[0] = True  # guarantee at least one high-value store
        other_types = self.rng.choice(A_VALUE_TYPES_NON_HIGH, size=n)
        a_value_type = np.where(is_high, "High Value", other_types)

        org_path = self.rng.choice(ORG_PATHS, size=n)
        private_domain_type = self.rng.choice(PRIVATE_DOMAIN_TYPES, size=n)

        offsets = self.rng.integers(760, 900, size=n)
        opening_date = [pd.Timestamp(today - timedelta(days=int(d))) for d in offsets]

        return pd.DataFrame({
            "store_key": store_key,
            "store_id": store_id,
            "brand_name": brand_name,
            "org_path": org_path,
            "private_domain_type": private_domain_type,
            "a_value_type": a_value_type,
            "opening_date": pd.to_datetime(opening_date),
        })

    # -------------------------------------------------------------- warehouses
    def _generate_warehouses(self):
        biz_id = [f"BG{i:03d}" for i in range(1, WAREHOUSE_COUNT + 1)]
        git_repo = [f"WH-{i:03d}" for i in range(1, WAREHOUSE_COUNT + 1)]
        return pd.DataFrame({"biz_id": biz_id, "git_repo": git_repo})

    # ------------------------------------------------------------------- sales
    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        store_keys = store_df["store_key"].to_numpy()
        hv_keys = store_df.loc[store_df["a_value_type"] == "High Value", "store_key"].to_numpy()
        opening_map = dict(zip(store_df["store_key"].tolist(), store_df["opening_date"].tolist()))
        biz_ids = warehouse_df["biz_id"].tolist()

        rows = []

        def make_row(key, trans_date, amount, biz):
            rows.append({
                "trans_date": trans_date,
                "store_key": key,
                "amount": amount,
                "biz_id": biz,
            })

        for _ in range(num_sales):
            if self.rng.random() < 0.8:
                key = int(self.rng.choice(hv_keys))
            else:
                key = int(self.rng.choice(store_keys))
            opening = pd.Timestamp(opening_map[key])
            days_ago = int(self.rng.integers(1, 730))
            trans_date = pd.Timestamp(today - timedelta(days=days_ago))
            amount = round(float(self.rng.uniform(50, 5000)), 2)
            biz = str(self.rng.choice(biz_ids))

            roll = self.rng.random()
            if roll < 0.03:
                amount = np.nan  # missing amount
            elif roll < 0.05:
                amount = -abs(amount) if self.rng.random() < 0.5 else 0.0  # non-positive amount
            elif roll < 0.07:
                trans_date = opening - timedelta(days=int(self.rng.integers(1, 31)))  # before opening

            make_row(key, trans_date, amount, biz)

            if self.rng.random() < 0.03:  # duplicate on composite key (biz_id, trans_date, store)
                dup_amount = round(float(self.rng.uniform(50, 5000)), 2)
                make_row(key, trans_date, dup_amount, biz)

        sales_df = pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        sales_df["store_key"] = sales_df["store_key"].astype(int)
        return sales_df.reset_index(drop=True)
