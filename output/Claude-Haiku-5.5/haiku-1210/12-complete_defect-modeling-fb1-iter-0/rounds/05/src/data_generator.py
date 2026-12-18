"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewels",
        "Velvet Timepiece",
        "Noble Leather",
        "Crest Cosmetics",
    ]
    ORG_PATHS = [
        "GroupA/East/Shanghai",
        "GroupA/North/Beijing",
        "GroupB/South/Shenzhen",
        "GroupB/West/Chengdu",
        "GroupC/Central/Wuhan",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "Membership App",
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

    def generate_all_data(self, num_stores, num_sales):
        """Generate simulated tables.

        Returns:
            (store_df, sales_df, warehouse_df) as pandas DataFrames.
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        rng = np.random.default_rng()
        now = pd.Timestamp(datetime.now()).normalize()

        # Store dimension table
        store_rows = []
        for i in range(num_stores):
            brand = self.BRANDS[i % len(self.BRANDS)]
            if rng.random() < 0.1:
                brand = None  # empty brand, to be filled as 'Unknown Brand'
            store_rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"ST{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self.ORG_PATHS[i % len(self.ORG_PATHS)],
                    "private_domain_type": self.PRIVATE_DOMAIN_TYPES[
                        i % len(self.PRIVATE_DOMAIN_TYPES)
                    ],
                    "a_value_type": "High Value" if i % 2 == 0 else "Standard Value",
                    "opening_date": now
                    - pd.Timedelta(days=int(rng.integers(900, 1200))),
                }
            )
        store_df = pd.DataFrame(store_rows, columns=self.STORE_COLUMNS)

        # Warehouse information table
        warehouse_df = pd.DataFrame(
            {
                "biz_id": list(self.BIZ_IDS),
                "git_repo": [f"WH_{biz}" for biz in self.BIZ_IDS],
            },
            columns=self.WAREHOUSE_COLUMNS,
        )

        # Sales detail table
        sales_rows = []
        for j in range(num_sales):
            roll = rng.random()

            # Duplicate of the previous record (exercises deduplication)
            if j > 0 and roll < 0.05:
                row = dict(sales_rows[-1])
                row["amount"] = round(float(rng.uniform(500, 5000)), 2)
                sales_rows.append(row)
                continue

            store = store_rows[j % num_stores]
            trans_date = now - pd.Timedelta(days=int(rng.integers(0, 365)))
            amount = round(float(rng.uniform(500, 5000)), 2)
            biz = self.BIZ_IDS[int(rng.integers(0, len(self.BIZ_IDS)))]

            if roll < 0.08:
                amount = None  # NULL amount
            elif roll < 0.11:
                amount = -amount if rng.random() < 0.5 else 0.0  # non-positive amount
            elif roll < 0.14:
                # transaction before store opening date
                trans_date = store["opening_date"] - pd.Timedelta(
                    days=int(rng.integers(1, 60))
                )

            sales_rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": biz,
                }
            )

        sales_df = pd.DataFrame(sales_rows, columns=self.SALES_COLUMNS)
        if not sales_df.empty:
            sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
            sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])

        return store_df, sales_df, warehouse_df
