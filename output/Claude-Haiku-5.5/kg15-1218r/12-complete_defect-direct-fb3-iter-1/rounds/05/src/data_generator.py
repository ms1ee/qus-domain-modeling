"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from datetime import datetime, timedelta

import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRAND_NAMES = [
        "Luxe Atelier",
        "Aurora Jewels",
        "Maison Verde",
        "Noble Timepiece",
        "Crystal Gate",
        "Velvet Oak",
    ]
    REGIONS = ["East", "South", "North", "West", "Central"]
    CITIES = ["Shanghai", "Shenzhen", "Beijing", "Chengdu", "Hangzhou", "Wuhan"]
    PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat", "Community Group"]
    A_VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
    WAREHOUSE_CODES = ["WH-SH-01", "WH-SZ-02", "WH-BJ-03", "WH-CD-04", "WH-HZ-05"]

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

    def __init__(self):
        self._rng = random.Random()

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        now = datetime.now()
        store_df = self._generate_stores(int(num_stores), now)
        sales_df = self._generate_sales(store_df, int(num_sales), now)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, now):
        rng = self._rng
        rows = []
        for i in range(1, max(num_stores, 0) + 1):
            days_back = rng.randint(365, 4 * 365)
            opening = now - timedelta(days=days_back)
            opening = datetime(opening.year, opening.month, opening.day)
            # Every third store (starting with store 1) is guaranteed to be High Value.
            if i % 3 == 1:
                a_type = "High Value"
            else:
                a_type = rng.choice(self.A_VALUE_TYPES)
            brand = None if rng.random() < 0.1 else rng.choice(self.BRAND_NAMES)
            org_path = "{}/{}/Store-{:04d}".format(
                rng.choice(self.REGIONS), rng.choice(self.CITIES), i
            )
            rows.append(
                {
                    "store_key": int(i),
                    "store_id": "S{:04d}".format(i),
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": rng.choice(self.PRIVATE_DOMAIN_TYPES),
                    "a_value_type": a_type,
                    "opening_date": pd.Timestamp(opening),
                }
            )
        df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        df["store_key"] = df["store_key"].astype("int64")
        return df

    def _make_sale(self, store, now, clean):
        rng = self._rng
        opening = pd.Timestamp(store["opening_date"]).to_pydatetime()
        span = max((now - opening).days, 1)
        trans = opening + timedelta(days=rng.randint(0, span))
        amount = round(rng.uniform(50, 3000), 2)
        biz_id = rng.choice(self.BIZ_IDS)

        if not clean:
            # Inject a small share of abnormal records for cleansing to remove.
            r = rng.random()
            if r < 0.03:
                amount = None
            elif r < 0.07:
                amount = -amount
            elif r < 0.10:
                trans = opening - timedelta(days=rng.randint(1, 60))

        return {
            "trans_date": trans,
            "store_key": int(store["store_key"]),
            "store_id": store["store_id"],
            "amount": amount,
            "biz_id": biz_id,
        }

    def _generate_sales(self, store_df, num_sales, now):
        rng = self._rng
        if store_df.empty or num_sales <= 0:
            return pd.DataFrame(columns=self.SALES_COLUMNS)

        stores = store_df.to_dict("records")
        records = []
        # First pass: one clean sale per store so every store joins to sales.
        for store in stores:
            if len(records) >= num_sales:
                break
            records.append(self._make_sale(store, now, clean=True))

        idx = 0
        while len(records) < num_sales:
            store = stores[idx % len(stores)]
            idx += 1
            record = self._make_sale(store, now, clean=False)
            records.append(record)
            # Occasionally duplicate a record (within the requested row count) to exercise deduplication.
            if len(records) < num_sales and rng.random() < 0.03:
                records.append(dict(record))

        df = pd.DataFrame(records[:num_sales], columns=self.SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["store_key"] = df["store_key"].astype("int64")
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df

    def _generate_warehouses(self):
        return pd.DataFrame(
            {"biz_id": self.BIZ_IDS, "git_repo": self.WAREHOUSE_CODES},
            columns=self.WAREHOUSE_COLUMNS,
        )
