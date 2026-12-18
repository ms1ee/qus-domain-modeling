"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Atelier",
    "Maison Orion",
    "Aurora Jewels",
    "Velvet Timepiece",
    "Crystal Boutique",
]
ORG_PATHS = [
    "Group/East/Shanghai",
    "Group/North/Beijing",
    "Group/South/Shenzhen",
    "Group/West/Chengdu",
]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
BIZ_WAREHOUSE = {
    "BG001": "wh-east-01",
    "BG002": "wh-north-02",
    "BG003": "wh-south-03",
    "BG004": "wh-west-04",
}

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["store_key", "trans_date", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())

        # Store dimension table
        store_rows = []
        for i in range(num_stores):
            brand = None if i % 7 == 3 else BRANDS[i % len(BRANDS)]  # some missing brands
            a_value_type = "High Value" if i % 4 != 3 else "Standard Value"
            private_domain = PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)]
            days_open = int(self.rng.integers(365, 1500))
            store_rows.append(
                {
                    "store_key": 1000 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": ORG_PATHS[i % len(ORG_PATHS)],
                    "private_domain_type": private_domain,
                    "a_value_type": a_value_type,
                    "opening_date": today - pd.Timedelta(days=days_open),
                }
            )
        store_df = pd.DataFrame(store_rows, columns=STORE_COLUMNS)

        # Sales detail table
        biz_ids = list(BIZ_WAREHOUSE.keys())
        sales_rows = []
        for j in range(num_sales):
            # Make sure every store gets at least one transaction first.
            s_idx = j if j < num_stores else int(self.rng.integers(num_stores))
            store = store_rows[s_idx]
            opening = store["opening_date"]
            span = max((today - opening).days, 0)

            if self.rng.random() < 0.03:
                # Abnormal record: transaction before the store opening date.
                trans = opening - pd.Timedelta(days=int(self.rng.integers(1, 60)))
            else:
                trans = opening + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))

            roll = self.rng.random()
            if roll < 0.02:
                amount = np.nan  # NULL amount
            elif roll < 0.05:
                amount = -round(float(self.rng.uniform(10, 500)), 2)  # abnormal amount
            else:
                amount = round(float(self.rng.uniform(50, 2000)), 2)

            biz_id = biz_ids[int(self.rng.integers(len(biz_ids)))]
            record = {
                "store_key": store["store_key"],
                "trans_date": trans,
                "amount": amount,
                "biz_id": biz_id,
            }
            sales_rows.append(record)
            if self.rng.random() < 0.05:
                sales_rows.append(dict(record))  # duplicate record

        sales_df = pd.DataFrame(sales_rows, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")

        # Warehouse information table
        warehouse_df = pd.DataFrame(
            [{"biz_id": k, "git_repo": v} for k, v in BIZ_WAREHOUSE.items()],
            columns=WAREHOUSE_COLUMNS,
        )

        return store_df, sales_df, warehouse_df
