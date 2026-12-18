"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxora",
        "Aurelia",
        "Maison Veil",
        "Noble Oak",
        "Crest Atelier",
        "Velvet Lane",
    ]
    RELEVANT_PRIVATE_DOMAIN_TYPES = [
        "WeChat Mini Program",
        "WeCom",
        "Official Account",
        "Member Community",
    ]
    OTHER_PRIVATE_DOMAIN_TYPE = "Other"
    HIGH_VALUE_LABEL = "High Value"
    NORMAL_VALUE_LABEL = "Normal Value"
    BUSINESS_GROUP_COUNT = 5
    TRANSACTION_WINDOW_DAYS = 365
    MIN_OPENING_DAYS_AGO = 400
    MAX_OPENING_DAYS_AGO = 700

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
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores=10, num_sales=100):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        now = pd.Timestamp(datetime.now()).normalize()
        store_df = self._generate_stores(num_stores, now)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(num_sales, store_df, now)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, now):
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            store_id = "S{:04d}".format(store_key)
            if self._rng.random() < 0.1:
                brand = None  # empty brand, to be filled during cleansing
            else:
                brand = str(self._rng.choice(self.BRANDS))
            org_path = "Region{}/City{}/Mall{:03d}".format(
                int(self._rng.integers(1, 5)),
                int(self._rng.integers(1, 20)),
                store_key,
            )
            if i % 3 != 2:
                idx = int(self._rng.integers(len(self.RELEVANT_PRIVATE_DOMAIN_TYPES)))
                private_type = self.RELEVANT_PRIVATE_DOMAIN_TYPES[idx]
            else:
                private_type = self.OTHER_PRIVATE_DOMAIN_TYPE
            a_value = self.HIGH_VALUE_LABEL if i % 2 == 0 else self.NORMAL_VALUE_LABEL
            opening_days = int(
                self._rng.integers(self.MIN_OPENING_DAYS_AGO, self.MAX_OPENING_DAYS_AGO)
            )
            opening_date = now - pd.Timedelta(days=opening_days)
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_type,
                    "a_value_type": a_value,
                    "opening_date": opening_date,
                }
            )
        df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self):
        rows = []
        for j in range(1, self.BUSINESS_GROUP_COUNT + 1):
            rows.append(
                {
                    "biz_id": "BG{:03d}".format(j),
                    "git_repo": "WH-{:03d}-repo".format(j),
                }
            )
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def _generate_sales(self, num_sales, store_df, now):
        store_keys = store_df["store_key"].tolist()
        openings = dict(zip(store_df["store_key"], store_df["opening_date"]))
        rows = []
        if not store_keys:
            return pd.DataFrame(rows, columns=self.SALES_COLUMNS)

        for k in range(num_sales):
            store_key = store_keys[k % len(store_keys)]
            opening = openings[store_key]
            days_back = int(self._rng.integers(0, self.TRANSACTION_WINDOW_DAYS))
            trans_date = now - pd.Timedelta(days=days_back)
            if self._rng.random() < 0.02:
                # simulated abnormal record: transaction before store opening
                trans_date = opening - pd.Timedelta(days=int(self._rng.integers(1, 30)))
            amount = round(float(self._rng.uniform(50.0, 3000.0)), 2)
            r = self._rng.random()
            if r < 0.03:
                amount = np.nan
            elif r < 0.06:
                amount = float(self._rng.choice([0.0, -99.0]))
            biz_id = "BG{:03d}".format(int(self._rng.integers(1, self.BUSINESS_GROUP_COUNT + 1)))
            row = {
                "trans_date": trans_date,
                "store_key": store_key,
                "amount": amount,
                "biz_id": biz_id,
            }
            rows.append(row)
            if self._rng.random() < 0.02:
                # simulated duplicated record
                rows.append(dict(row))

        df = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
