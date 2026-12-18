"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd
from datetime import datetime


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxora",
        "Maison Lune",
        "Aurelia",
        "Velvet & Co",
        "Crestline",
        "Noble Atelier",
    ]
    DOMAIN_TYPES = [
        "WeChat Mini Program",
        "Enterprise WeChat",
        "App Member",
        "Community Group",
    ]
    REGIONS = ["North", "South", "East", "West"]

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

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses(max(3, num_stores // 2))
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _pick(self, options):
        return options[int(self.rng.integers(len(options)))]

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            key = i + 1
            brand = None if self.rng.random() < 0.1 else self._pick(self.BRANDS)
            value_type = "High Value" if (i == 0 or self.rng.random() < 0.5) else "Normal Value"
            opening = today - pd.Timedelta(days=int(self.rng.integers(730, 1461)))
            org_path = (
                f"{self._pick(self.REGIONS)}/City{int(self.rng.integers(1, 6))}"
                f"/Mall{int(self.rng.integers(1, 20))}"
            )
            rows.append(
                {
                    "store_key": key,
                    "store_id": f"S{key:05d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": self._pick(self.DOMAIN_TYPES),
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self, num_biz):
        rows = [
            {"biz_id": f"BG{i:03d}", "git_repo": f"WH-REPO-{i:03d}"}
            for i in range(1, num_biz + 1)
        ]
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        biz_ids = warehouse_df["biz_id"].tolist()
        num_stores = len(store_df)
        rows = []
        for i in range(num_sales):
            # Make sure every store receives at least one transaction when possible.
            idx = i if i < num_stores else int(self.rng.integers(num_stores))
            store = store_df.iloc[idx]
            # The first sale is always a valid transaction so that the pipeline
            # yields data for the first (always High Value) store.
            planted_bad = i != 0
            if planted_bad and self.rng.random() < 0.05:
                # Planted outlier: transaction earlier than store opening date.
                trans_date = store["opening_date"] - pd.Timedelta(days=int(self.rng.integers(1, 60)))
            else:
                trans_date = today - pd.Timedelta(days=int(self.rng.integers(0, 730)))

            r = self.rng.random()
            if planted_bad and r < 0.03:
                amount = np.nan  # NULL amount
            elif planted_bad and r < 0.06:
                amount = -round(float(self.rng.uniform(10, 500)), 2)  # abnormal amount
            else:
                amount = round(float(self.rng.uniform(50, 2000)), 2)

            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": int(store["store_key"]),
                    "amount": amount,
                    "biz_id": self._pick(biz_ids),
                }
            )

        sales = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        if num_sales > 0:
            # Planted duplicates to exercise composite-key deduplication.
            dup_n = max(1, int(round(num_sales * 0.05)))
            dup_idx = self.rng.integers(0, num_sales, dup_n)
            sales = pd.concat([sales, sales.iloc[dup_idx]], ignore_index=True)
            sales = sales.iloc[self.rng.permutation(len(sales))].reset_index(drop=True)

        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = sales["amount"].astype(float)
        sales["store_key"] = sales["store_key"].astype(int)
        return sales
