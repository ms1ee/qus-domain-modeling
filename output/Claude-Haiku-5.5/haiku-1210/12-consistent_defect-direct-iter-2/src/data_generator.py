"""Simulated multi-source data generator for high-value store analytics."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    BRANDS = ["Luxe Atelier", "Aurora Jewels", "Summit Watches", "Velvet Home", "Crest Beauty"]
    DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise"]
    BIZ_CODES = ["BIZ001", "BIZ002", "BIZ003", "BIZ004"]
    WAREHOUSES = ["east-wh", "west-wh", "south-wh", "north-wh"]

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(num_sales, store_df)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        now = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        rows = []
        for i in range(num_stores):
            opening = now - timedelta(days=int(self.rng.integers(365, 1000)))
            rows.append({
                "store_key": 1000 + i,
                "store_id": f"S{i + 1:04d}",
                "brand_name": self.BRANDS[i % len(self.BRANDS)],
                "org_path": f"Region{i % 3 + 1}/City{i % 5 + 1}/Store{i + 1}",
                "private_domain_type": self.DOMAIN_TYPES[i % len(self.DOMAIN_TYPES)],
                "a_value_type": "High" if i % 2 == 0 else "Medium",
                "opening_date": opening,
            })
        store_df = pd.DataFrame(rows)
        # Introduce a missing brand name to exercise cleansing
        if num_stores > 1:
            store_df.loc[num_stores - 1, "brand_name"] = None
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_warehouses(self):
        return pd.DataFrame({
            "biz_id": self.BIZ_CODES,
            "git_repo": self.WAREHOUSES,
        })

    def _generate_sales(self, num_sales, store_df):
        now = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        rows = []
        n_stores = len(store_df)
        for j in range(num_sales):
            store = store_df.iloc[j % n_stores]
            opening = pd.Timestamp(store["opening_date"]).to_pydatetime()
            span = max((now - opening).days, 0)
            offset = int(self.rng.integers(0, span + 1))
            trans_date = opening + timedelta(days=offset)
            amount = round(float(self.rng.uniform(100, 20000)), 2)
            rows.append({
                "trans_date": trans_date,
                "store_key": int(store["store_key"]),
                "amount": amount,
                "biz_id": self.BIZ_CODES[j % len(self.BIZ_CODES)],
            })

        sales_df = pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = sales_df["amount"].astype(float)

        # Inject dirty records to exercise cleansing: NULL amount, non-positive amount, duplicates
        if len(sales_df) > 3:
            sales_df.loc[3, "amount"] = np.nan
        if len(sales_df) > 7:
            sales_df.loc[7, "amount"] = -50.0
        if len(sales_df) > 2:
            sales_df = pd.concat([sales_df, sales_df.head(2)], ignore_index=True)

        return sales_df.reset_index(drop=True)
