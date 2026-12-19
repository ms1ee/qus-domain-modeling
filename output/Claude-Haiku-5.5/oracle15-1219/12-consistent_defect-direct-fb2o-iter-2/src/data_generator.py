"""Simulated multi-source data generation for high-value store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxora",
        "Aurelia Boutique",
        "Velvet Crown",
        "Maison Azure",
        "Sterling Vogue",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai/Flagship",
        "HQ/East/Hangzhou/Mall",
        "HQ/North/Beijing/Central",
        "HQ/South/Shenzhen/Plaza",
        "HQ/West/Chengdu/Center",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Headquarters Direct",
        "Regional Focus",
        "Franchise Partner",
        "Community Circle",
    ]
    VALUE_TYPES = ["High Value", "Medium Value", "Low Value"]
    VALUE_WEIGHTS = [0.4, 0.35, 0.25]
    WAREHOUSES = [
        ("BIZ001", "wh-east-01"),
        ("BIZ002", "wh-east-02"),
        ("BIZ003", "wh-north-01"),
        ("BIZ004", "wh-south-01"),
        ("BIZ005", "wh-west-01"),
    ]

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

    def generate_all_data(self, num_stores=50, num_sales=1000):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames.

        The generated data contains a small amount of dirty records (missing
        amounts, negative amounts, pre-opening dates, duplicates) so that the
        cleansing stage has something to remove. The first store is always a
        qualifying high-value store with a valid first sale, so the processed
        output is never empty for num_stores >= 1 and num_sales >= num_stores.
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        rng = np.random.default_rng()
        today = pd.Timestamp(datetime.now().date())
        num_wh = len(self.WAREHOUSES)

        warehouse_df = pd.DataFrame(self.WAREHOUSES, columns=self.WAREHOUSE_COLUMNS)

        store_rows = []
        store_biz = []
        for i in range(num_stores):
            store_key = i + 1
            brand = str(rng.choice(self.BRANDS))
            if i != 0 and rng.random() < 0.03:
                brand = None
            org_path = str(rng.choice(self.ORG_PATHS))
            private_type = str(rng.choice(self.PRIVATE_DOMAIN_TYPES))
            value_type = str(rng.choice(self.VALUE_TYPES, p=self.VALUE_WEIGHTS))
            if i == 0:
                value_type = "High Value"
                private_type = "Headquarters Direct"
            opening = today - pd.Timedelta(days=int(rng.integers(730, 1461)))
            store_rows.append(
                {
                    "store_key": store_key,
                    "store_id": f"ST{store_key:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_type,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
            store_biz.append(self.WAREHOUSES[i % num_wh][0])

        store_df = pd.DataFrame(store_rows, columns=self.STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])

        sales_rows = []
        for j in range(num_sales):
            si = j if j < num_stores else int(rng.integers(num_stores))
            store = store_rows[si]
            opening = store["opening_date"]
            span = max((today - opening).days - 1, 0)
            trans_date = opening + pd.Timedelta(days=int(rng.integers(0, span + 1)))
            amount = round(float(rng.uniform(50, 5000)), 2)
            row = {
                "trans_date": trans_date,
                "store_key": store["store_key"],
                "amount": amount,
                "biz_id": store_biz[si],
            }
            if j >= num_stores:
                r = rng.random()
                if r < 0.03:
                    row["amount"] = None
                elif r < 0.06:
                    row["amount"] = -amount
                elif r < 0.09:
                    row["trans_date"] = opening - pd.Timedelta(days=int(rng.integers(1, 60)))
                elif r < 0.12 and sales_rows:
                    row = dict(sales_rows[-1])
            sales_rows.append(row)

        sales_df = pd.DataFrame(sales_rows, columns=self.SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"])

        return store_df, sales_df, warehouse_df
