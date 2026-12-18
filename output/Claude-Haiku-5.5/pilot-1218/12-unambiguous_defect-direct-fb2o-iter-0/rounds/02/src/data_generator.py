"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = ["Lumiere", "Aurora Home", "Nordic Pearl", "Velvet Oak", "Sunrise Atelier"]
    PRIVATE_DOMAIN_TYPES = ["Direct", "Franchise", "Partner", "Other"]
    REGIONS = ["North", "South", "East", "West"]
    OPENING_START = pd.Timestamp("2019-01-01")
    OPENING_SPAN_DAYS = 3 * 365
    HISTORY_DAYS = 730
    AMOUNT_MIN = 50.0
    AMOUNT_MAX = 5000.0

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
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores=10, num_sales=100):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 1:
            raise ValueError("num_sales must be at least 1")

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses(max(3, num_stores // 2))
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        rows = []
        for i in range(num_stores):
            key = i + 1
            brand = None if i % 7 == 3 else self.BRANDS[i % len(self.BRANDS)]
            region = self.REGIONS[i % len(self.REGIONS)]
            domain = self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)]
            value_type = "High Value" if i % 2 == 0 else "Normal"
            if i == 0:
                # Guarantee at least one relevant high-value store.
                domain = "Direct"
                value_type = "High Value"
            opening = self.OPENING_START + pd.Timedelta(
                days=int(self.rng.integers(0, self.OPENING_SPAN_DAYS))
            )
            rows.append(
                {
                    "store_key": key,
                    "store_id": f"ST{key:04d}",
                    "brand_name": brand,
                    "org_path": f"HQ/{region}/District{i % 3 + 1}",
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=self.STORE_COLUMNS)

    def _generate_warehouses(self, num_warehouses):
        rows = []
        for i in range(num_warehouses):
            rows.append(
                {
                    "biz_id": f"BIZ{i + 1:03d}",
                    "git_repo": f"warehouse-{i + 1:02d}",
                }
            )
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        end = pd.Timestamp.now().normalize()
        biz_ids = warehouse_df["biz_id"].tolist()
        num_stores = len(store_df)
        rows = []

        for i in range(num_sales):
            store = store_df.iloc[i % num_stores]
            opening = pd.Timestamp(store["opening_date"])
            start = max(opening, end - pd.Timedelta(days=self.HISTORY_DAYS))
            span = max((end - start).days, 0)
            trans_date = start + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            amount = round(float(self.rng.uniform(self.AMOUNT_MIN, self.AMOUNT_MAX)), 2)
            biz_id = biz_ids[int(self.rng.integers(0, len(biz_ids)))]

            row = {
                "trans_date": trans_date,
                "store_key": int(store["store_key"]),
                "amount": amount,
                "biz_id": biz_id,
            }

            # Inject dirty records after the first clean pass so that every store
            # receives at least one valid record in the first num_stores rows.
            if i >= num_stores:
                r = self.rng.random()
                if r < 0.03:
                    row["amount"] = np.nan
                elif r < 0.06:
                    row["amount"] = -amount
                elif r < 0.09:
                    row["trans_date"] = opening - pd.Timedelta(days=int(self.rng.integers(1, 30)))
                elif r < 0.12 and rows:
                    row = dict(rows[-1])  # duplicate of the previous record

            rows.append(row)

        sales_df = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        return sales_df
