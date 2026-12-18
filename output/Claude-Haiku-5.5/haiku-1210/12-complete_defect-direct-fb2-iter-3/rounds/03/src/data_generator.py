"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from typing import Tuple

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Avenue",
    "Maison Aurora",
    "Prestige Corner",
    "Velvet Lane",
    "Oro Boutique",
    "Crest & Co",
]

REGIONS = {
    "East China": ["Shanghai", "Hangzhou", "Nanjing"],
    "North China": ["Beijing", "Tianjin"],
    "South China": ["Shenzhen", "Guangzhou"],
    "West China": ["Chengdu", "Xi'an"],
}

PRIVATE_DOMAIN_TYPES = ["WeCom", "Mini Program", "Official Account", "Community Group"]
A_VALUE_TYPES = ["High Value", "Normal Value"]
BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]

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


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed: int = 42) -> None:
        self.seed = seed
        self._rng = np.random.default_rng(seed)
        self._py_rng = random.Random(seed)

    def generate_all_data(
        self, num_stores: int, num_sales: int
    ) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_store_table(num_stores)
        warehouse_df = self._generate_warehouse_table()
        sales_df = self._generate_sales_table(store_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_store_table(self, num_stores: int) -> pd.DataFrame:
        today = pd.Timestamp.now().normalize()
        records = []
        region_names = list(REGIONS.keys())
        for i in range(num_stores):
            key = i + 1
            region = self._py_rng.choice(region_names)
            city = self._py_rng.choice(REGIONS[region])
            # Some brand names are left empty to exercise missing-value handling.
            brand = None if i % 7 == 6 else self._py_rng.choice(BRAND_NAMES)
            a_value = "High Value" if i % 2 == 0 else "Normal Value"
            opening = today - pd.Timedelta(days=int(self._rng.integers(900, 1500)))
            records.append(
                {
                    "store_key": key,
                    "store_id": f"S{key:05d}",
                    "brand_name": brand,
                    "org_path": f"{region}/{city}/Store-{key:04d}",
                    "private_domain_type": self._py_rng.choice(PRIVATE_DOMAIN_TYPES),
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(records, columns=STORE_COLUMNS)

    def _generate_warehouse_table(self) -> pd.DataFrame:
        records = [
            {"biz_id": biz, "git_repo": f"WH-{idx + 1:03d}"}
            for idx, biz in enumerate(BIZ_IDS)
        ]
        return pd.DataFrame(records, columns=WAREHOUSE_COLUMNS)

    def _generate_sales_table(self, store_df: pd.DataFrame, num_sales: int) -> pd.DataFrame:
        today = pd.Timestamp.now().normalize()
        n = len(store_df)
        records = []
        for i in range(num_sales):
            # Every store receives at least one transaction when num_sales >= num_stores.
            idx = i if i < n else int(self._rng.integers(0, n))
            store = store_df.iloc[idx]
            opening = pd.Timestamp(store["opening_date"])
            span = max(1, (today - opening).days)
            trans_date = opening + pd.Timedelta(days=int(self._rng.integers(0, span)))
            amount = round(float(self._rng.uniform(20, 3000)), 2)
            biz = BIZ_IDS[int(self._rng.integers(0, len(BIZ_IDS)))]

            # Inject dirty records after the guaranteed-clean prefix.
            if i >= n:
                if i % 13 == 5:
                    amount = None
                elif i % 19 == 7:
                    amount = -abs(amount)
                elif i % 29 == 3:
                    trans_date = opening - pd.Timedelta(days=15)

            records.append(
                {
                    "trans_date": trans_date,
                    "store_key": int(store["store_key"]),
                    "amount": amount,
                    "biz_id": biz,
                }
            )

        sales_df = pd.DataFrame(records, columns=SALES_COLUMNS)
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])

        # Add a small set of duplicated rows to exercise deduplication.
        if len(sales_df) >= 20:
            duplicates = sales_df.sample(frac=0.05, random_state=self.seed)
            sales_df = pd.concat([sales_df, duplicates], ignore_index=True)

        sales_df = sales_df.sample(frac=1, random_state=self.seed).reset_index(drop=True)
        return sales_df
