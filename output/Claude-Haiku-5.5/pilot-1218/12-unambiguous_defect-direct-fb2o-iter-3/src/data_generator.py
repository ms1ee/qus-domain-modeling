"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store_df     - store dimension table
  * sales_df     - sales detail table (contains deliberate dirty records so the
                   cleansing logic has something to remove)
  * warehouse_df - warehouse information table (biz_id -> git_repo)
"""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    BRANDS = [
        "LuxeHome",
        "Aurora Beauty",
        "Nordic Living",
        "Velvet Atelier",
        "Summit Outdoor",
        "Crimson Jewelry",
        "Verde Organics",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Membership Domain",
        "Mini Program Domain",
        "Enterprise WeChat Domain",
        "Public Domain",
    ]
    BIZ_IDS = ["BG001", "BG002", "BG003"]

    def __init__(self):
        self.rng = np.random.default_rng(42)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        now = datetime.now()
        rng = self.rng

        # ---------- store dimension table ----------
        store_records = []
        for i in range(num_stores):
            store_key = i + 1
            brand = str(rng.choice(self.BRANDS))
            if rng.random() < 0.10:
                brand = None  # missing brand, to be filled during cleansing
            org_path = str(rng.choice(self.ORG_PATHS))
            private_domain_type = str(rng.choice(self.PRIVATE_DOMAIN_TYPES))
            a_value_type = "High Value" if rng.random() < 0.70 else "Normal Value"
            if i == 0:
                # guarantee at least one store that survives the high-value filter
                private_domain_type = "Membership Domain"
                a_value_type = "High Value"
            opening_days_ago = int(rng.integers(400, 1000))
            opening_date = pd.Timestamp((now - timedelta(days=opening_days_ago)).date())
            store_records.append(
                {
                    "store_key": store_key,
                    "store_id": f"S{store_key:05d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_domain_type,
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
                }
            )
        store_df = pd.DataFrame(store_records)
        store_df["store_key"] = store_df["store_key"].astype(int)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])

        # ---------- sales detail table ----------
        sales_records = []
        for i in range(num_sales):
            store = store_records[i % num_stores]  # round-robin keeps every store active
            opening = store["opening_date"].to_pydatetime()
            span = max((now - opening).days, 1)
            offset_days = int(rng.integers(0, span))
            seconds = int(rng.integers(0, 86400))
            trans = opening + timedelta(days=offset_days, seconds=seconds)
            if trans > now:
                trans = now
            if rng.random() < 0.05:
                # outlier: transaction before the store opened
                trans = opening - timedelta(days=int(rng.integers(1, 30)), seconds=seconds)

            amount = round(float(rng.uniform(10.0, 5000.0)), 2)
            r = rng.random()
            if r < 0.03:
                amount = np.nan  # NULL amount
            elif r < 0.05:
                amount = float(rng.choice([0.0, -round(float(rng.uniform(1.0, 500.0)), 2)]))

            record = {
                "trans_date": trans,
                "store_key": int(store["store_key"]),
                "amount": amount,
                "biz_id": str(rng.choice(self.BIZ_IDS)),
            }
            sales_records.append(record)
            if rng.random() < 0.03:
                sales_records.append(dict(record))  # duplicate record

        sales_df = pd.DataFrame(
            sales_records, columns=["trans_date", "store_key", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["store_key"] = sales_df["store_key"].astype(int)
        sales_df["amount"] = sales_df["amount"].astype(float)
        if len(sales_df) > 0:
            sales_df = sales_df.iloc[rng.permutation(len(sales_df))].reset_index(drop=True)

        # ---------- warehouse information table ----------
        warehouse_df = pd.DataFrame(
            {
                "biz_id": self.BIZ_IDS,
                "git_repo": [f"WH-{i + 1:03d}" for i in range(len(self.BIZ_IDS))],
            }
        )

        return store_df, sales_df, warehouse_df
