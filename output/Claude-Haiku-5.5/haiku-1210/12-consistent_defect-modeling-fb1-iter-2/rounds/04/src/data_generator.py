"""Simulated multi-source data generation for high-value store analytics."""

from datetime import date

import numpy as np
import pandas as pd

BRANDS = ["Luxe Avenue", "Prime Atelier", "Orion Jewels", "Maison Verde", "Azure Boutique"]

# (a_value_type, private_domain_type) profiles cycled across stores.
# Only the first three profiles pass the high-value filter in the processor,
# the last one is deliberately excluded to exercise the filter.
STORE_PROFILES = [
    ("High", "Headquarters Direct"),
    ("High", "Regional Focus"),
    ("Low", "Headquarters Direct"),
    ("High", "Franchise Partner"),
]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames.

        store_df has exactly num_stores rows and sales_df exactly num_sales rows.
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(date.today()).normalize()
        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses(max(1, min(5, num_stores)))
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            a_value_type, private_domain_type = STORE_PROFILES[i % len(STORE_PROFILES)]
            brand = BRANDS[i % len(BRANDS)]
            if i % 6 == 5:
                brand = None  # missing brand, to be filled with default value
            opening = today - pd.Timedelta(days=int(self._rng.integers(400, 1200)))
            rows.append({
                "store_key": 1001 + i,
                "store_id": f"S{i + 1:04d}",
                "brand_name": brand,
                "org_path": f"East Region/City {i % 4 + 1}/Store {i + 1:04d}",
                "private_domain_type": private_domain_type,
                "a_value_type": a_value_type,
                "opening_date": pd.Timestamp(opening),
            })
        store_df = pd.DataFrame(rows)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_warehouses(self, num_warehouses):
        rows = []
        for i in range(num_warehouses):
            rows.append({
                "biz_id": f"BIZ{i + 1:03d}",
                "git_repo": f"warehouse-{i + 1:02d}",
            })
        return pd.DataFrame(rows)

    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        rows = []
        biz_ids = warehouse_df["biz_id"].tolist()
        num_stores = len(store_df)

        j = 0
        while len(rows) < num_sales:
            if j < num_stores:
                s_idx = j
            else:
                s_idx = int(self._rng.integers(0, num_stores))
            store = store_df.iloc[s_idx]
            opening = pd.Timestamp(store["opening_date"])
            span_days = max(0, (today - opening).days)
            offset = int(self._rng.integers(0, span_days + 1))
            trans_date = opening + pd.Timedelta(days=offset)
            biz_id = biz_ids[int(self._rng.integers(0, len(biz_ids)))]
            amount = round(float(self._rng.uniform(50.0, 2500.0)), 2)

            r = self._rng.random()
            if r < 0.03:
                amount = np.nan  # NULL amount
            elif r < 0.06:
                amount = -round(float(self._rng.uniform(0.0, 100.0)), 2)  # abnormal amount
            elif r < 0.09:
                trans_date = opening - pd.Timedelta(days=int(self._rng.integers(1, 60)))  # before opening

            row = {
                "store_key": int(store["store_key"]),
                "store_id": store["store_id"],
                "biz_id": biz_id,
                "trans_date": pd.Timestamp(trans_date),
                "amount": amount,
            }
            rows.append(row)
            if len(rows) < num_sales and self._rng.random() < 0.05:
                rows.append(dict(row))  # duplicate record, counted within num_sales
            j += 1

        sales_df = pd.DataFrame(rows[:num_sales],
                                columns=["store_key", "store_id", "biz_id", "trans_date", "amount"])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df.reset_index(drop=True)
