"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewels",
        "Velvet Timepieces",
        "Maison Lumiere",
        "Crest Cosmetics",
        "Noble Leather",
        "Opal Boutique",
        "Sterling Home",
    ]
    ORG_PATHS = [
        "HQ/East Region/Shanghai/Flagship",
        "HQ/North Region/Beijing/Central",
        "HQ/South Region/Shenzhen/Mall-A",
        "HQ/West Region/Chengdu/Plaza",
        "HQ/Central Region/Wuhan/Mall-B",
    ]
    PRIVATE_DOMAIN_TYPES = ["WeCom", "Mini Program", "Official Account", "App"]
    NON_HIGH_VALUE_TYPES = ["Standard Value", "Low Value"]
    NUM_BIZ = 5

    STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
    ]
    SALES_COLUMNS = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed=42):
        self.seed = seed

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)
        rng = np.random.default_rng(self.seed)
        today = pd.Timestamp(datetime.now().date())

        warehouse_df = self._generate_warehouses()
        store_df = self._generate_stores(num_stores, rng, today)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, rng, today)
        return store_df, sales_df, warehouse_df

    def _generate_warehouses(self):
        rows = [
            {"biz_id": f"BG{j:03d}", "git_repo": f"wh-repo-{j:02d}"}
            for j in range(1, self.NUM_BIZ + 1)
        ]
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def _generate_stores(self, num_stores, rng, today):
        rows = []
        for i in range(num_stores):
            is_high = (i % 2 == 0) or rng.random() < 0.3
            brand = self.BRANDS[int(rng.integers(len(self.BRANDS)))]
            if rng.random() < 0.08:
                brand = None  # simulate missing brand names
            org_path = self.ORG_PATHS[int(rng.integers(len(self.ORG_PATHS)))]
            pd_type = self.PRIVATE_DOMAIN_TYPES[
                int(rng.integers(len(self.PRIVATE_DOMAIN_TYPES)))
            ]
            if is_high:
                a_value_type = "High Value"
            else:
                a_value_type = self.NON_HIGH_VALUE_TYPES[
                    int(rng.integers(len(self.NON_HIGH_VALUE_TYPES)))
                ]
            opening = today - pd.Timedelta(days=int(rng.integers(730, 2190)))
            rows.append(
                {
                    "store_key": 1001 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": pd_type,
                    "a_value_type": a_value_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=self.STORE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, num_sales, rng, today):
        if num_sales == 0 or store_df.empty or warehouse_df.empty:
            return pd.DataFrame(columns=self.SALES_COLUMNS)

        is_high = store_df["a_value_type"].eq("High Value").to_numpy()
        high_idx = np.flatnonzero(is_high)
        all_idx = np.arange(len(store_df))
        biz_ids = warehouse_df["biz_id"].tolist()
        store_records = store_df.to_dict("records")

        rows = []
        for _ in range(num_sales):
            if len(high_idx) > 0 and rng.random() < 0.85:
                pool = high_idx
            else:
                pool = all_idx
            store = store_records[int(pool[int(rng.integers(len(pool)))])]
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 1)

            if rng.random() < 0.04:
                # abnormal record: transaction before store opening
                trans_date = opening - pd.Timedelta(days=int(rng.integers(1, 60)))
            else:
                trans_date = opening + pd.Timedelta(days=int(rng.integers(0, span)))

            amount = round(float(rng.uniform(50, 5000)), 2)
            r = rng.random()
            if r < 0.03:
                amount = np.nan  # NULL amount
            elif r < 0.06:
                amount = -round(float(rng.uniform(1, 100)), 2)  # abnormal amount

            row = {
                "trans_date": trans_date,
                "store_key": store["store_key"],
                "store_id": store["store_id"],
                "amount": amount,
                "biz_id": biz_ids[int(rng.integers(len(biz_ids)))],
            }
            rows.append(row)
            if rng.random() < 0.05:
                rows.append(dict(row))  # duplicate record

        sales_df = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df
