"""Simulated multi-source data generator for high-value store analytics."""

import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Avenue",
        "Maison Aurora",
        "Crown Atelier",
        "Velvet Lane",
        "Oro Boutique",
        "Celeste Home",
    ]
    REGIONS = {
        "East": ["Shanghai", "Hangzhou", "Nanjing"],
        "North": ["Beijing", "Tianjin", "Jinan"],
        "South": ["Shenzhen", "Guangzhou", "Xiamen"],
        "West": ["Chengdu", "Chongqing", "Xian"],
    }
    PRIVATE_DOMAIN_TYPES = ["WeCom", "Mini Program", "Official Account", "App"]
    A_VALUE_TYPES_LOW = ["Normal Value", "Low Value"]
    BASE_OPENING = datetime(2018, 1, 1)
    OPENING_SPAN_DAYS = 1500
    NUM_WAREHOUSES = 5
    MISSING_BRAND_RATE = 0.08
    NULL_AMOUNT_RATE = 0.03
    NONPOSITIVE_AMOUNT_RATE = 0.02
    OUTLIER_DATE_RATE = 0.05
    DUPLICATE_RATE = 0.05
    SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]

    def __init__(self, seed=None):
        self._np_rng = np.random.default_rng(seed)
        self._py_rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        warehouse_df = self.generate_warehouse_data(self.NUM_WAREHOUSES)
        store_df = self.generate_store_data(num_stores)
        sales_df = self.generate_sales_data(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def generate_warehouse_data(self, num_warehouses=5):
        """Warehouse information table: biz_id, git_repo (warehouse code)."""
        rows = []
        for i in range(1, int(num_warehouses) + 1):
            rows.append(
                {
                    "biz_id": f"BIZ{i:03d}",
                    "git_repo": f"WH-REPO-{i:03d}",
                }
            )
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def generate_store_data(self, num_stores):
        """Store dimension table."""
        rows = []
        regions = list(self.REGIONS.keys())
        for i in range(1, int(num_stores) + 1):
            opening = self.BASE_OPENING + timedelta(
                days=int(self._np_rng.integers(0, self.OPENING_SPAN_DAYS))
            )
            if i == 1:
                a_value_type = "High Value"
            elif self._py_rng.random() < 0.5:
                a_value_type = "High Value"
            else:
                a_value_type = self._py_rng.choice(self.A_VALUE_TYPES_LOW)

            brand = self._py_rng.choice(self.BRANDS)
            if self._py_rng.random() < self.MISSING_BRAND_RATE:
                brand = None

            region = self._py_rng.choice(regions)
            city = self._py_rng.choice(self.REGIONS[region])

            rows.append(
                {
                    "store_key": i,
                    "store_id": f"ST{i:05d}",
                    "brand_name": brand,
                    "org_path": f"HQ/{region}/{city}",
                    "private_domain_type": self._py_rng.choice(
                        self.PRIVATE_DOMAIN_TYPES
                    ),
                    "a_value_type": a_value_type,
                    "opening_date": pd.Timestamp(opening),
                }
            )
        return pd.DataFrame(
            rows,
            columns=[
                "store_key",
                "store_id",
                "brand_name",
                "org_path",
                "private_domain_type",
                "a_value_type",
                "opening_date",
            ],
        )

    def _clean_sales_row(self, store, now, biz_ids):
        """A valid sales row: after opening, positive amount, non-null."""
        opening = pd.Timestamp(store["opening_date"])
        span = max(1, (now - opening).days)
        trans_date = opening + timedelta(days=self._py_rng.randint(0, span))
        return {
            "trans_date": trans_date,
            "store_key": int(store["store_key"]),
            "amount": round(self._py_rng.uniform(20.0, 5000.0), 2),
            "biz_id": self._py_rng.choice(biz_ids),
        }

    def _noisy_sales_row(self, store, now, biz_ids):
        """A sales row that may contain outliers or NULL values."""
        opening = pd.Timestamp(store["opening_date"])
        if self._py_rng.random() < self.OUTLIER_DATE_RATE:
            # Transaction earlier than store opening (abnormal record).
            trans_date = opening - timedelta(days=self._py_rng.randint(1, 60))
        else:
            span = max(1, (now - opening).days)
            trans_date = opening + timedelta(days=self._py_rng.randint(0, span))

        amount = round(self._py_rng.uniform(20.0, 5000.0), 2)
        r = self._py_rng.random()
        if r < self.NULL_AMOUNT_RATE:
            amount = None
        elif r < self.NULL_AMOUNT_RATE + self.NONPOSITIVE_AMOUNT_RATE:
            amount = -abs(amount)

        return {
            "trans_date": trans_date,
            "store_key": int(store["store_key"]),
            "amount": amount,
            "biz_id": self._py_rng.choice(biz_ids),
        }

    def generate_sales_data(self, store_df, warehouse_df, num_sales):
        """Sales detail table: trans_date, store_key, amount, biz_id.

        Each High Value store receives one clean sales row first (when
        num_sales allows), so that the joined High Value data is never empty
        for small inputs. Remaining rows carry the usual noise.
        """
        columns = list(self.SALES_COLUMNS)
        if store_df is None or store_df.empty or int(num_sales) <= 0:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now().date())
        biz_ids = warehouse_df["biz_id"].tolist()
        store_records = store_df.to_dict(orient="records")
        high_records = [
            r for r in store_records
            if str(r.get("a_value_type", "")).strip() == "High Value"
        ]

        rows = []
        for i in range(int(num_sales)):
            if i < len(high_records):
                row = self._clean_sales_row(high_records[i], now, biz_ids)
                rows.append(row)
                continue

            store = self._py_rng.choice(store_records)
            row = self._noisy_sales_row(store, now, biz_ids)
            rows.append(row)
            if self._py_rng.random() < self.DUPLICATE_RATE:
                rows.append(dict(row))

        df = pd.DataFrame(rows, columns=columns)
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce").astype(float)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        return df.reset_index(drop=True)
