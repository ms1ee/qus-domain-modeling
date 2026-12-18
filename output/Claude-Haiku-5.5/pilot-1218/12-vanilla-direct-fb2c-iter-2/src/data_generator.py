"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


BRANDS = [
    "Luxe Atelier",
    "Maison Aurora",
    "Velvet Lane",
    "Crest & Co",
    "Ivory Harbor",
    "Noble Thread",
]

ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/East/Hangzhou",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]

PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
OTHER_VALUE_TYPES = ["Mid Value", "Low Value"]

# biz_id -> warehouse code (git_repo)
BIZ_WAREHOUSES = {
    "BG01": "wh-east-01",
    "BG02": "wh-north-02",
    "BG03": "wh-south-03",
    "BG04": "wh-west-04",
}


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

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
        self.seed = seed
        self._rng = np.random.default_rng(seed)

    def _pick(self, options):
        return options[int(self._rng.integers(len(options)))]

    def generate_all_data(self, num_stores=10, num_sales=100):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())

        # ---- store dimension table ----
        store_rows = []
        for i in range(num_stores):
            brand = None if i % 7 == 3 else self._pick(BRANDS)  # some missing brands
            if i == 0:
                private_domain = "Headquarters Direct"
                value_type = "High Value"
            else:
                private_domain = self._pick(PRIVATE_DOMAIN_TYPES)
                if self._rng.random() < 0.7:
                    value_type = "High Value"
                else:
                    value_type = self._pick(OTHER_VALUE_TYPES)
            opening = today - pd.Timedelta(days=int(self._rng.integers(800, 1500)))
            store_rows.append(
                {
                    "store_key": f"SK{i + 1:04d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self._pick(ORG_PATHS),
                    "private_domain_type": private_domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(store_rows, columns=self.STORE_COLUMNS)

        # ---- sales detail table ----
        sales_rows = []
        biz_ids = list(BIZ_WAREHOUSES.keys())
        for j in range(num_sales):
            if j < num_stores:
                idx = j
            else:
                idx = int(self._rng.integers(num_stores))
            store = store_rows[idx]
            opening = store["opening_date"]
            trans = today - pd.Timedelta(days=int(self._rng.integers(0, 730)))
            amount = round(float(self._rng.uniform(50, 3000)), 2)

            roll = self._rng.random()
            if roll < 0.03:
                amount = np.nan  # NULL amount
            elif roll < 0.06:
                amount = -abs(amount)  # invalid non-positive amount
            elif roll < 0.08:
                trans = opening - pd.Timedelta(days=int(self._rng.integers(1, 30)))  # before opening

            sales_rows.append(
                {
                    "trans_date": trans,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": self._pick(biz_ids),
                }
            )

        # inject some duplicate records (copy of previous row) keeping total count fixed
        for k in range(1, len(sales_rows)):
            if self._rng.random() < 0.03:
                sales_rows[k] = dict(sales_rows[k - 1])

        sales_df = pd.DataFrame(sales_rows, columns=self.SALES_COLUMNS)
        if not sales_df.empty:
            sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
            sales_df["amount"] = sales_df["amount"].astype(float)

        # ---- warehouse information table ----
        warehouse_df = pd.DataFrame(
            {
                "biz_id": list(BIZ_WAREHOUSES.keys()),
                "git_repo": list(BIZ_WAREHOUSES.values()),
            },
            columns=self.WAREHOUSE_COLUMNS,
        )

        return store_df, sales_df, warehouse_df
