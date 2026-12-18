"""Simulated multi-source data generation for store operations analytics.

Produces three pandas DataFrames:
  * store dimension table
  * sales detail table (including some dirty records for cleansing)
  * warehouse information table
"""

from datetime import datetime
from typing import Tuple

import numpy as np
import pandas as pd

import config


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    BRANDS = [
        "Aurora Jewelry",
        "Lumen Beauty",
        "Velvet Watch",
        "Orchid Fashion",
        "Nova Leather",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Guangzhou",
        "HQ/West/Chengdu",
    ]
    BUSINESS_GROUPS = ["BIZ001", "BIZ002", "BIZ003"]
    NON_HIGH_VALUE_TYPES = ["Normal Value", "Low Value"]

    STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "opening_date",
        "a_value_type",
    ]
    SALES_COLUMNS = ["store_key", "store_id", "trans_date", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self):
        self._rng = np.random.default_rng()

    def generate_all_data(
        self, num_stores: int, num_sales: int
    ) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Generate store, sales and warehouse tables.

        Returns:
            (store_df, sales_df, warehouse_df)
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must not be negative")

        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Store dimension
    # ------------------------------------------------------------------
    def _generate_stores(self, num_stores: int) -> pd.DataFrame:
        today = pd.Timestamp(datetime.now().date())
        rows = []
        for i in range(num_stores):
            # Roughly two thirds of stores are high value; the first store is
            # always a relevant high-value store so that the pipeline has data.
            if i == 0 or i % 3 != 2:
                a_value = config.HIGH_VALUE_TYPE
            else:
                a_value = str(self._rng.choice(self.NON_HIGH_VALUE_TYPES))

            if i == 0:
                private_type = str(self._rng.choice(config.RELEVANT_PRIVATE_DOMAIN_TYPES))
            else:
                private_type = str(self._rng.choice(config.ALL_PRIVATE_DOMAIN_TYPES))

            brand = str(self._rng.choice(self.BRANDS))
            if self._rng.random() < 0.1:
                brand = None  # simulate missing brand names

            rows.append(
                {
                    "store_key": f"K{i + 1:05d}",
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": str(self._rng.choice(self.ORG_PATHS)),
                    "private_domain_type": private_type,
                    "opening_date": today - pd.Timedelta(days=int(self._rng.integers(200, 900))),
                    "a_value_type": a_value,
                }
            )

        df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    # ------------------------------------------------------------------
    # Sales detail
    # ------------------------------------------------------------------
    def _generate_sales(self, store_df: pd.DataFrame, num_sales: int) -> pd.DataFrame:
        if num_sales == 0 or store_df.empty:
            empty = pd.DataFrame(columns=self.SALES_COLUMNS)
            empty["trans_date"] = pd.to_datetime(empty["trans_date"])
            empty["amount"] = empty["amount"].astype(float)
            return empty

        today = pd.Timestamp(datetime.now().date())
        end = today - pd.Timedelta(days=1)
        rows = []

        for _ in range(num_sales):
            idx = int(self._rng.integers(len(store_df)))
            store = store_df.iloc[idx]
            opening = pd.Timestamp(store["opening_date"])

            start = max(opening, today - pd.Timedelta(days=365))
            span = max((end - start).days, 1)
            trans_date = start + pd.Timedelta(days=int(self._rng.integers(0, span + 1)))
            amount = round(float(self._rng.uniform(200.0, 12000.0)), 2)

            # Inject dirty records for the cleansing stage.
            roll = self._rng.random()
            if roll < 0.03:
                amount = np.nan  # NULL amount
            elif roll < 0.06:
                amount = 0.0 if self._rng.random() < 0.5 else -amount  # abnormal amount
            elif roll < 0.09:
                trans_date = opening - pd.Timedelta(days=int(self._rng.integers(1, 30)))  # before opening

            row = {
                "store_key": store["store_key"],
                "store_id": store["store_id"],
                "trans_date": trans_date,
                "amount": amount,
                "biz_id": str(self._rng.choice(self.BUSINESS_GROUPS)),
            }
            rows.append(row)

            # Occasionally duplicate a record to exercise deduplication.
            if self._rng.random() < 0.05:
                rows.append(dict(row))

        df = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = df["amount"].astype(float)
        return df

    # ------------------------------------------------------------------
    # Warehouse information
    # ------------------------------------------------------------------
    def _generate_warehouses(self) -> pd.DataFrame:
        rows = [
            {"biz_id": biz, "git_repo": f"warehouse-{biz.lower()}"}
            for biz in self.BUSINESS_GROUPS
        ]
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)
