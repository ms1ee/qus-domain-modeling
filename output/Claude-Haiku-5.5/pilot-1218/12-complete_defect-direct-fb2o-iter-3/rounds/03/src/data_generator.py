"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Aurora Jewels",
    "Maison Lumiere",
    "Velvet Atelier",
    "Oriental Silk",
    "Crown Watch Co",
    "Noble Leather",
]
ORG_PATHS = [
    "HQ/East/Shanghai/Flagship",
    "HQ/East/Hangzhou/Mall",
    "HQ/North/Beijing/Central",
    "HQ/South/Shenzhen/Plaza",
    "HQ/West/Chengdu/Mall",
    "HQ/South/Guangzhou/Outlet",
]
PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Enterprise WeChat",
    "Membership Community",
    "Official App",
]
A_VALUE_TYPES = ["High Value", "Mid Value", "Low Value"]
A_VALUE_PROBS = [0.4, 0.35, 0.25]
WAREHOUSE_CODES = [
    "WH-EAST-01",
    "WH-NORTH-01",
    "WH-SOUTH-01",
    "WH-WEST-01",
    "WH-CENTRAL-01",
]

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)
        self._py = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        today = pd.Timestamp(datetime.now().date())

        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, n, today):
        rng = self._rng
        a_types = [A_VALUE_TYPES[i] for i in rng.choice(len(A_VALUE_TYPES), size=n, p=A_VALUE_PROBS)]
        if "High Value" not in a_types:
            a_types[0] = "High Value"

        brands = []
        for _ in range(n):
            if rng.random() < 0.05:
                brands.append(None)  # missing brand, cleaned later
            else:
                brands.append(BRAND_NAMES[int(rng.integers(len(BRAND_NAMES)))])

        org_paths = [ORG_PATHS[int(rng.integers(len(ORG_PATHS)))] for _ in range(n)]
        domains = [PRIVATE_DOMAIN_TYPES[int(rng.integers(len(PRIVATE_DOMAIN_TYPES)))] for _ in range(n)]
        offsets = rng.integers(365, 1096, size=n)
        openings = [today - pd.Timedelta(days=int(d)) for d in offsets]

        return pd.DataFrame(
            {
                "store_key": np.arange(1, n + 1, dtype=int),
                "store_id": [f"STORE{k:04d}" for k in range(1, n + 1)],
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": domains,
                "a_value_type": a_types,
                "opening_date": pd.to_datetime(openings),
            },
            columns=STORE_COLUMNS,
        )

    # --------------------------------------------------------------- warehouse
    def _generate_warehouses(self):
        biz_ids = [f"BIZ{i:03d}" for i in range(1, len(WAREHOUSE_CODES) + 1)]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": list(WAREHOUSE_CODES)}, columns=WAREHOUSE_COLUMNS)

    # ------------------------------------------------------------------ sales
    def _generate_sales(self, num_sales, store_df, warehouse_df, today):
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        rng = self._rng
        high = store_df[store_df["a_value_type"] == "High Value"]
        biz_ids = warehouse_df["biz_id"].tolist()
        rows = []

        for i in range(num_sales):
            # Most transactions go to high-value stores; the first row is always a clean high-value sale
            if i == 0 or (len(high) > 0 and rng.random() < 0.7):
                store = high.iloc[int(rng.integers(len(high)))]
            else:
                store = store_df.iloc[int(rng.integers(len(store_df)))]

            opening = pd.Timestamp(store["opening_date"])
            span_days = max((today - opening).days, 0)
            trans_date = opening + pd.Timedelta(days=int(rng.integers(0, span_days + 1)))
            amount = round(float(rng.gamma(shape=2.0, scale=400.0)) + 20.0, 2)

            if i > 0:
                r = rng.random()
                if r < 0.04:
                    amount = None  # NULL amount
                elif r < 0.07:
                    amount = -abs(amount)  # invalid amount
                elif r < 0.09:
                    trans_date = opening - pd.Timedelta(days=int(rng.integers(1, 31)))  # before opening

            rows.append(
                {
                    "trans_date": trans_date.normalize(),
                    "store_key": int(store["store_key"]),
                    "amount": np.nan if amount is None else float(amount),
                    "biz_id": biz_ids[int(rng.integers(len(biz_ids)))],
                }
            )

        # Inject a few exact duplicate rows to exercise deduplication
        n_dup = int(num_sales * 0.03)
        for _ in range(n_dup):
            rows.append(dict(self._py.choice(rows[1:] if len(rows) > 1 else rows)))

        sales_df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["store_key"] = sales_df["store_key"].astype(int)
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df.reset_index(drop=True)
