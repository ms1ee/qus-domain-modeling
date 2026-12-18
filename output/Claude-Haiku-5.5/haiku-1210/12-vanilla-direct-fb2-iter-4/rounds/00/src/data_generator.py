"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = ["LuxeWatch", "AuraJewel", "Maison Verre", "Crest Leather", None]
    ORG_PATHS = [
        "East China/Shanghai/Flagship",
        "East China/Hangzhou/Mall",
        "North China/Beijing/Central",
        "South China/Shenzhen/Premium",
        "West China/Chengdu/Plaza",
    ]
    DOMAIN_TYPES = [
        "Headquarters Direct",
        "Regional Focus",
        "Franchise Partner",
        "Online Marketplace",
    ]
    OTHER_VALUE_TYPES = ["Medium Value", "Low Value"]
    BIZ_WAREHOUSE = {
        "BG01": "wh-east-01",
        "BG02": "wh-west-02",
        "BG03": "wh-south-03",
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
    SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def _pick(self, options):
        return options[int(self.rng.integers(0, len(options)))]

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

        # Store dimension table
        stores = []
        for i in range(num_stores):
            if i == 0:
                value_type, domain = "High Value", "Headquarters Direct"
            elif i == 1:
                value_type, domain = "High Value", "Regional Focus"
            else:
                if self.rng.random() < 0.4:
                    value_type = "High Value"
                else:
                    value_type = self._pick(self.OTHER_VALUE_TYPES)
                domain = self._pick(self.DOMAIN_TYPES)
            opening = today - timedelta(days=int(self.rng.integers(365, 1500)))
            stores.append(
                {
                    "store_key": i + 1,
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": self._pick(self.BRANDS),
                    "org_path": self._pick(self.ORG_PATHS),
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(stores, columns=self.STORE_COLUMNS)

        # Assign sales to stores (every store gets at least one sale when possible)
        if num_sales >= num_stores:
            idx = list(range(num_stores))
            idx += [int(x) for x in self.rng.integers(0, num_stores, size=num_sales - num_stores)]
            idx = [int(x) for x in idx]
            self.rng.shuffle(idx)
        else:
            idx = [int(x) for x in self.rng.choice(num_stores, size=num_sales, replace=False)]

        biz_ids = list(self.BIZ_WAREHOUSE.keys())
        sales = []
        for j, s_i in enumerate(idx):
            store = stores[s_i]
            opening = store["opening_date"]
            span = max((today - opening).days, 1)
            trans = opening + timedelta(days=int(self.rng.integers(0, span)))
            amount = round(float(self.rng.uniform(20, 3000)), 2)

            # Inject dirty data for cleansing logic
            if j % 25 == 3:
                amount = np.nan  # NULL amount
            elif j % 25 == 7:
                amount = 0.0  # non-positive amount
            elif j % 25 == 11:
                trans = opening - timedelta(days=int(self.rng.integers(1, 30)))  # before opening

            sales.append(
                {
                    "trans_date": trans,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": self._pick(biz_ids),
                }
            )
        sales_df = pd.DataFrame(sales, columns=self.SALES_COLUMNS)

        # Add a few duplicate rows for deduplication logic
        if len(sales_df) > 0:
            dup = sales_df.head(min(3, len(sales_df))).copy()
            sales_df = pd.concat([sales_df, dup], ignore_index=True)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])

        # Warehouse information table
        warehouse_df = pd.DataFrame(
            {
                "biz_id": list(self.BIZ_WAREHOUSE.keys()),
                "git_repo": list(self.BIZ_WAREHOUSE.values()),
            }
        )

        return store_df, sales_df, warehouse_df
