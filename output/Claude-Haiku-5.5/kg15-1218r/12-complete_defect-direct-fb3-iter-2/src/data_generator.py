"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = ["Luxe Atelier", "Aurora Jewelry", "Velvet Home", "Maison Noir", "Crystal Bloom"]
    REGIONS = ["East", "North", "South", "West", "Central"]
    CITIES = ["Shanghai", "Beijing", "Shenzhen", "Chengdu", "Wuhan", "Hangzhou"]
    PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat", "Community Group"]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
    BASE_OPENING = pd.Timestamp("2019-01-01")

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def _today(self):
        return pd.Timestamp(datetime.now().date())

    def _generate_stores(self, num_stores):
        num_stores = int(num_stores)
        today = self._today()
        rows = []
        for i in range(1, num_stores + 1):
            store_id = f"S{i:05d}"
            brand = self.BRANDS[int(self.rng.integers(0, len(self.BRANDS)))]
            if self.rng.random() < 0.1:
                brand = None  # simulated missing brand names
            region = self.REGIONS[int(self.rng.integers(0, len(self.REGIONS)))]
            city = self.CITIES[int(self.rng.integers(0, len(self.CITIES)))]
            pd_type = self.PRIVATE_DOMAIN_TYPES[int(self.rng.integers(0, len(self.PRIVATE_DOMAIN_TYPES)))]
            opening = self.BASE_OPENING + pd.Timedelta(days=int(self.rng.integers(0, 1500)))
            if opening > today:
                opening = today - pd.Timedelta(days=int(self.rng.integers(1, 365)))
            a_value_type = "High Value" if i % 2 == 1 else "Normal Value"
            rows.append({
                "store_key": i,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": f"{region}/{city}/{store_id}",
                "private_domain_type": pd_type,
                "opening_date": opening,
                "a_value_type": a_value_type,
            })
        store_df = pd.DataFrame(rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "opening_date", "a_value_type",
        ])
        store_df["store_key"] = store_df["store_key"].astype("int64")
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_warehouse(self):
        rows = []
        for idx, biz in enumerate(self.BIZ_IDS, start=1):
            rows.append({"biz_id": biz, "git_repo": f"WH-REPO-{idx:03d}"})
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_sales(self, store_df, num_sales):
        num_sales = int(num_sales)
        today = self._today()
        store_keys = pd.to_numeric(store_df["store_key"]).astype("int64")
        openings = pd.to_datetime(store_df["opening_date"])
        opening = dict(zip(store_keys.tolist(), openings.tolist()))
        all_keys = store_keys.tolist()
        hv_mask = store_df["a_value_type"].astype(str).str.strip().str.lower() == "high value"
        hv_keys = store_keys[hv_mask.values].tolist()
        if not hv_keys:
            hv_keys = all_keys

        rows = []
        for _ in range(num_sales):
            if self.rng.random() < 0.8:
                key = int(hv_keys[int(self.rng.integers(0, len(hv_keys)))])
            else:
                key = int(all_keys[int(self.rng.integers(0, len(all_keys)))])
            open_date = pd.Timestamp(opening[key])
            if self.rng.random() < 0.05:
                # simulated outlier: transaction before store opening
                trans = open_date - pd.Timedelta(days=int(self.rng.integers(1, 200)))
            else:
                trans = open_date + pd.Timedelta(days=int(self.rng.integers(0, 1200)))
                if trans > today:
                    trans = today - pd.Timedelta(days=int(self.rng.integers(0, 365)))
            r = self.rng.random()
            if r < 0.03:
                amount = np.nan  # simulated NULL amount
            elif r < 0.06:
                amount = round(float(-self.rng.uniform(0, 100)), 2)  # simulated invalid amount
            else:
                amount = round(float(self.rng.uniform(10, 5000)), 2)
            biz = self.BIZ_IDS[int(self.rng.integers(0, len(self.BIZ_IDS)))]
            rows.append({
                "trans_date": trans,
                "store_key": key,
                "amount": amount,
                "biz_id": biz,
            })

        # simulated duplicates
        n_dup = max(1, int(len(rows) * 0.05)) if rows else 0
        for _ in range(n_dup):
            src = dict(rows[int(self.rng.integers(0, len(rows)))])
            if not pd.isna(src["amount"]):
                src["amount"] = round(float(src["amount"]) * 1.1, 2)
            rows.append(src)

        sales_df = pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["store_key"] = sales_df["store_key"].astype("int64")
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        sales_df["biz_id"] = sales_df["biz_id"].astype(str)
        return sales_df

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouse()
        sales_df = self._generate_sales(store_df, num_sales)
        return store_df, sales_df, warehouse_df
