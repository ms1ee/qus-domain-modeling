"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]

SALES_COLUMNS = [
    "trans_date",
    "store_key",
    "store_id",
    "amount",
    "biz_id",
]

WAREHOUSE_COLUMNS = [
    "biz_id",
    "git_repo",
]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewels",
        "Velvet Home",
        "Noble Timepiece",
        "Crystal Bloom",
        "Prestige Auto",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Community Operated"]
    BUSINESS_GROUPS = ["BG01", "BG02", "BG03"]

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

        now = pd.Timestamp.now().normalize()
        stores = self._build_stores(num_stores, now)

        store_df = pd.DataFrame(
            [{col: s[col] for col in STORE_COLUMNS} for s in stores],
            columns=STORE_COLUMNS,
        )
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])

        sales_df = self._build_sales(stores, num_sales, now)
        warehouse_df = self._build_warehouse()
        return store_df, sales_df, warehouse_df

    def _build_stores(self, num_stores, now):
        stores = []
        for i in range(num_stores):
            store_id = f"S{i + 1:04d}"
            brand = self.BRANDS[i % len(self.BRANDS)]
            if i % 4 == 3:
                brand = None  # missing brand, filled during cleansing
            private_type = self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)]
            value_type = "High Value" if i % 2 == 0 else "Standard Value"
            opening = now - pd.Timedelta(days=int(self.rng.integers(365, 1095)))
            stores.append(
                {
                    "store_key": 1000 + i,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": f"Group{i % 3 + 1}/Region{i % 4 + 1}/{store_id}",
                    "private_domain_type": private_type,
                    "a_value_type": value_type,
                    "opening_date": opening,
                    "biz_id": self.BUSINESS_GROUPS[i % len(self.BUSINESS_GROUPS)],
                }
            )
        return stores

    def _build_sales(self, stores, num_sales, now):
        records = []
        for j in range(num_sales):
            # Guarantee every store has at least one transaction when possible.
            idx = j if j < len(stores) else int(self.rng.integers(len(stores)))
            store = stores[idx]
            span_days = max((now - store["opening_date"]).days, 1)

            offset = int(self.rng.integers(0, span_days + 1))
            trans_date = store["opening_date"] + pd.Timedelta(days=offset)
            if self.rng.random() < 0.02:
                # Simulated pre-opening record (outlier to be cleansed)
                trans_date = store["opening_date"] - pd.Timedelta(days=int(self.rng.integers(1, 30)))

            amount = round(float(self.rng.uniform(50, 3000)), 2)
            r = self.rng.random()
            if r < 0.03:
                amount = np.nan  # NULL amount
            elif r < 0.05:
                amount = -amount  # non-positive amount

            records.append(
                {
                    "trans_date": trans_date,
                    "store_key": store["store_key"],
                    "store_id": store["store_id"],
                    "amount": amount,
                    "biz_id": store["biz_id"],
                }
            )

        sales_df = pd.DataFrame(records, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df

    def _build_warehouse(self):
        warehouse_df = pd.DataFrame(
            {
                "biz_id": self.BUSINESS_GROUPS,
                "git_repo": [f"wh-{biz.lower()}" for biz in self.BUSINESS_GROUPS],
            },
            columns=WAREHOUSE_COLUMNS,
        )
        return warehouse_df
