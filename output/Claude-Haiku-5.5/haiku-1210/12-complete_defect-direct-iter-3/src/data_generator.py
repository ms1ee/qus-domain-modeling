"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store dimension table  (store_key, store_id, brand_name, org_path,
                            private_domain_type, a_value_type, opening_date)
  * sales detail table     (trans_date, store_key, amount, biz_id)
  * warehouse table        (biz_id, git_repo)

The generated data intentionally contains a small amount of dirty records
(empty brand names, NULL / negative amounts, transactions before the store
opening date and duplicated rows) so that the cleansing logic of the
DataProcessor can be exercised.
"""

import random

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    BRAND_NAMES = [
        "Luxe Atelier",
        "Maison Orient",
        "Aurora Jewels",
        "Velvet Timepiece",
        "Noble Leather",
        "Crystal Garden",
    ]
    REGIONS = ["East", "South", "North", "West"]
    CITIES = {
        "East": ["Shanghai", "Hangzhou"],
        "South": ["Shenzhen", "Guangzhou"],
        "North": ["Beijing", "Tianjin"],
        "West": ["Chengdu", "Xian"],
    }
    PRIVATE_DOMAIN_TYPES = [
        "WeChat Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "Membership Community",
    ]
    VALUE_TYPES = ["Normal Value", "Low Value"]

    NUM_BUSINESS_GROUPS = 5
    OPENING_START = pd.Timestamp("2020-01-01")
    OPENING_SPAN_DAYS = 4 * 365
    HIGH_VALUE_RATIO = 0.4
    MISSING_BRAND_RATIO = 0.1
    BAD_RECORD_RATIO = 0.03
    DUPLICATE_RATIO = 0.05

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

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)
        self._py_rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)
        store_df = self.generate_store_table(num_stores)
        warehouse_df = self.generate_warehouse_table()
        sales_df = self.generate_sales_table(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def generate_store_table(self, num_stores):
        """Create the store dimension table."""
        rows = []
        for i in range(num_stores):
            region = self._py_rng.choice(self.REGIONS)
            city = self._py_rng.choice(self.CITIES[region])
            district = f"District-{self._py_rng.randint(1, 9)}"
            org_path = f"HQ/{region}/{city}/{district}"

            # Store 0 is always a high-value store so the pipeline has data.
            if i == 0 or self._py_rng.random() < self.HIGH_VALUE_RATIO:
                a_value_type = "High Value"
            else:
                a_value_type = self._py_rng.choice(self.VALUE_TYPES)

            brand = self._py_rng.choice(self.BRAND_NAMES)
            if self._py_rng.random() < self.MISSING_BRAND_RATIO:
                brand = ""  # simulated missing brand name

            opening = self.OPENING_START + pd.Timedelta(
                days=int(self._rng.integers(0, self.OPENING_SPAN_DAYS))
            )

            rows.append(
                {
                    "store_key": 1001 + i,
                    "store_id": f"ST{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": self._py_rng.choice(
                        self.PRIVATE_DOMAIN_TYPES
                    ),
                    "a_value_type": a_value_type,
                    "opening_date": opening,
                }
            )

        df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def generate_warehouse_table(self):
        """Create the warehouse information table."""
        rows = []
        for k in range(1, self.NUM_BUSINESS_GROUPS + 1):
            rows.append({"biz_id": f"BG{k:03d}", "git_repo": f"repo-wh-{k:02d}"})
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def generate_sales_table(self, store_df, warehouse_df, num_sales):
        """Create the sales detail table, including some dirty records."""
        records = []
        biz_ids = warehouse_df["biz_id"].tolist()
        end = pd.Timestamp.now().normalize()

        if store_df.empty or num_sales == 0:
            return pd.DataFrame(records, columns=self.SALES_COLUMNS)

        for _ in range(num_sales):
            idx = int(self._rng.integers(len(store_df)))
            store = store_df.iloc[idx]
            opening = pd.Timestamp(store["opening_date"])

            span = max((end - opening).days, 1)
            trans_date = opening + pd.Timedelta(days=int(self._rng.integers(0, span)))
            amount = round(float(self._rng.uniform(50, 5000)), 2)
            biz_id = biz_ids[int(self._rng.integers(len(biz_ids)))]

            if self._py_rng.random() < self.BAD_RECORD_RATIO:
                kind = self._py_rng.choice(["null", "negative", "early"])
                if kind == "null":
                    amount = np.nan
                elif kind == "negative":
                    amount = -amount
                else:
                    trans_date = opening - pd.Timedelta(
                        days=self._py_rng.randint(1, 30)
                    )

            record = {
                "trans_date": trans_date,
                "store_key": int(store["store_key"]),
                "amount": amount,
                "biz_id": biz_id,
            }
            records.append(record)

            if self._py_rng.random() < self.DUPLICATE_RATIO:
                records.append(dict(record))

        df = pd.DataFrame(records, columns=self.SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
