"""Generates simulated multi-source store, sales and warehouse tables."""

from datetime import datetime

import numpy as np
import pandas as pd

from config import HIGH_VALUE_TYPE, RELEVANT_PRIVATE_DOMAIN_TYPES

ALL_PRIVATE_DOMAIN_TYPES = RELEVANT_PRIVATE_DOMAIN_TYPES + ["App", "Offline Membership"]
BRAND_NAMES = ["Luxe Atelier", "Aurora Jewelry", "Maison Verde", "Noble Timepiece", "Velvet Cosmetics"]
ORG_PATHS = ["HQ/East/Shanghai", "HQ/North/Beijing", "HQ/South/Guangzhou", "HQ/West/Chengdu"]
NUM_WAREHOUSES = 4

STORE_COLUMNS = ["store_key", "store_id", "brand_name", "org_path",
                 "private_domain_type", "a_value_type", "opening_date"]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Creates reproducible simulated datasets containing deliberate data quality issues."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())
        warehouse_df = self._generate_warehouses()
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_warehouses(self):
        rows = [{"biz_id": f"BIZ{k:03d}", "git_repo": f"WH{k:03d}"}
                for k in range(1, NUM_WAREHOUSES + 1)]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            is_high = (i % 3) != 2
            ptype = ALL_PRIVATE_DOMAIN_TYPES[i % len(ALL_PRIVATE_DOMAIN_TYPES)]
            brand = BRAND_NAMES[i % len(BRAND_NAMES)]
            if i % 5 == 4:
                brand = None  # simulate missing brand names
            opening = today - pd.Timedelta(days=int(self.rng.integers(365, 1500)))
            rows.append({
                "store_key": f"SK{i + 1:04d}",
                "store_id": f"S{i + 1:04d}",
                "brand_name": brand,
                "org_path": ORG_PATHS[i % len(ORG_PATHS)],
                "private_domain_type": ptype,
                "a_value_type": HIGH_VALUE_TYPE if is_high else "Standard Value",
                "opening_date": opening.normalize(),
            })
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        stores = store_df.to_dict("records")
        biz_ids = warehouse_df["biz_id"].tolist()
        n_stores = len(stores)
        rows = []

        for j in range(num_sales):
            # The first rows guarantee every store has at least one clean transaction.
            if j < n_stores:
                store = stores[j]
            else:
                store = stores[int(self.rng.integers(n_stores))]

            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 0)
            trans = opening + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            biz = biz_ids[int(self.rng.integers(len(biz_ids)))]
            amount = round(float(self.rng.uniform(50, 5000)), 2)

            if j >= n_stores:
                roll = self.rng.random()
                if roll < 0.03:
                    # transaction earlier than the store opening date (outlier)
                    trans = opening - pd.Timedelta(days=int(self.rng.integers(1, 30)))
                elif roll < 0.06:
                    # non-positive amount (outlier)
                    amount = -amount
                elif roll < 0.09:
                    # NULL amount (missing value)
                    amount = None

            rows.append({
                "trans_date": trans.normalize(),
                "store_key": store["store_key"],
                "amount": amount,
                "biz_id": biz,
            })

        # Inject exact duplicates to exercise deduplication.
        if rows:
            for _ in range(num_sales // 20):
                idx = int(self.rng.integers(len(rows)))
                rows.append(dict(rows[idx]))

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
