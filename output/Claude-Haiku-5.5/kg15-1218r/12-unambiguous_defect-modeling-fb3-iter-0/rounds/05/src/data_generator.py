"""Simulated multi-source data generator for high-value retail store analytics."""

import random

import numpy as np
import pandas as pd

HIGH_VALUE_LABEL = "High Value"
STANDARD_VALUE_LABEL = "Standard Value"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Member", "Community", "Mini Program"]
PRIVATE_DOMAIN_TYPES = RELEVANT_PRIVATE_DOMAIN_TYPES + ["Official Account"]
BRAND_NAMES = [
    "Luxe Maison",
    "Aurora Jewelry",
    "Velvet Atelier",
    "Noble Watch Co",
    "Crystal Boutique",
]
ORG_PATHS = [
    "Group/East/Shanghai/Flagship",
    "Group/North/Beijing/Mall",
    "Group/South/Shenzhen/Plaza",
    "Group/West/Chengdu/Outlet",
]
WAREHOUSE_CODES = ["BZ001", "BZ002", "BZ003", "BZ004"]

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store dimension, sales and warehouse tables."""

    def __init__(self):
        self._rng = np.random.default_rng(42)
        self._py = random.Random(42)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be a non-negative integer")
        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, int(num_sales))
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        today = pd.Timestamp.now().normalize()
        rows = []
        hv_count = 0
        std_count = 0
        for i in range(num_stores):
            if self._py.random() < 0.08:
                brand = None  # simulates missing brand information
            else:
                brand = self._py.choice(BRAND_NAMES)

            if i % 2 == 0:
                # High-value stores cycle through the relevant private domain types.
                a_value = HIGH_VALUE_LABEL
                pdt = RELEVANT_PRIVATE_DOMAIN_TYPES[hv_count % len(RELEVANT_PRIVATE_DOMAIN_TYPES)]
                hv_count += 1
            else:
                # Standard stores cycle through all private domain types.
                a_value = STANDARD_VALUE_LABEL
                pdt = PRIVATE_DOMAIN_TYPES[std_count % len(PRIVATE_DOMAIN_TYPES)]
                std_count += 1

            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self._py.choice(ORG_PATHS),
                    "private_domain_type": pdt,
                    "opening_date": today - pd.Timedelta(days=int(self._rng.integers(365, 1000))),
                    "a_value_type": a_value,
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": WAREHOUSE_CODES,
                "git_repo": [f"wh-{code.lower()}-repo" for code in WAREHOUSE_CODES],
            },
            columns=WAREHOUSE_COLUMNS,
        )

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        today = pd.Timestamp.now().normalize()
        rows = []
        n_stores = len(store_df)
        n_wh = len(warehouse_df)
        for _ in range(num_sales):
            store = store_df.iloc[int(self._rng.integers(n_stores))]
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 1)
            trans_date = opening + pd.Timedelta(days=int(self._rng.integers(0, span)))
            amount = round(float(self._rng.uniform(50, 3000)), 2)

            roll = self._py.random()
            if roll < 0.03:
                amount = None  # NULL amount, removed during cleansing
            elif roll < 0.05:
                amount = 0.0  # non-positive amount outlier
            elif roll < 0.07:
                # transaction earlier than the store opening date
                trans_date = opening - pd.Timedelta(days=int(self._rng.integers(1, 60)))

            biz_id = warehouse_df["biz_id"].iloc[int(self._rng.integers(n_wh))]
            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        if len(df) > 0:
            # inject duplicate records to exercise deduplication
            k = max(1, int(len(df) * 0.05))
            dup_idx = self._rng.choice(len(df), size=k, replace=False)
            df = pd.concat([df, df.iloc[dup_idx]], ignore_index=True)

        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        df = df.sort_values("trans_date", kind="mergesort").reset_index(drop=True)
        return df[SALES_COLUMNS]
