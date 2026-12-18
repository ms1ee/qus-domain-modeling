"""Simulated multi-source data generator for high-value store operations analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Atelier",
    "Maison Aurora",
    "Crown Jewel",
    "Velvet Oak",
    "Azure Boutique",
]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
ORG_REGIONS = ["East", "West", "North", "South"]
BUSINESS_GROUPS = ["BG001", "BG002", "BG003"]
WAREHOUSE_REPOS = {
    "BG001": "wh-east-01",
    "BG002": "wh-west-02",
    "BG003": "wh-north-03",
}


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames.
        store_df has exactly num_stores rows and sales_df exactly num_sales rows."""
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)
        today = pd.Timestamp(datetime.now().date())

        store_df = self._generate_store_table(num_stores, today)
        sales_df = self._generate_sales_table(store_df, num_sales, today)
        warehouse_df = self._generate_warehouse_table()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Store dimension table
    # ------------------------------------------------------------------ #
    def _generate_store_table(self, num_stores, today):
        records = []
        for i in range(num_stores):
            brand = BRAND_NAMES[i % len(BRAND_NAMES)]
            # Some brand names are missing to exercise the cleansing step.
            if i > 0 and self._rng.random() < 0.1:
                brand = None
            opening = today - pd.Timedelta(days=int(self._rng.integers(365, 1500)))
            records.append(
                {
                    "store_key": 1000 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": (
                        f"HQ/{ORG_REGIONS[i % len(ORG_REGIONS)]}"
                        f"/Region{i % 5 + 1:02d}/Store{i + 1:04d}"
                    ),
                    "private_domain_type": PRIVATE_DOMAIN_TYPES[
                        i % len(PRIVATE_DOMAIN_TYPES)
                    ],
                    "a_value_type": "High" if i % 2 == 0 else "Medium",
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(records)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    # ------------------------------------------------------------------ #
    # Sales detail table
    # ------------------------------------------------------------------ #
    def _generate_sales_table(self, store_df, num_sales, today):
        keys = store_df["store_key"].tolist()
        openings = pd.to_datetime(store_df["opening_date"]).tolist()
        n = len(keys)

        records = []
        for k in range(num_sales):
            idx = k % n
            records.append(self._make_sale(keys[idx], openings[idx], today))

        # Overwrite the last few rows with anomalies (keeps the row count exact).
        # Row 0 is left untouched so the duplicate row has a valid original.
        if num_sales >= 2:
            key0 = keys[0]
            open0 = openings[0]
            biz0 = BUSINESS_GROUPS[0]
            base0 = dict(records[0])

            null_row = {"trans_date": base0["trans_date"], "store_key": key0,
                        "amount": np.nan, "biz_id": biz0}  # NULL amount
            neg_row = {"trans_date": base0["trans_date"], "store_key": key0,
                       "amount": -35.0, "biz_id": biz0}  # non-positive amount
            early_row = {"trans_date": open0 - pd.Timedelta(days=30), "store_key": key0,
                         "amount": 120.0, "biz_id": biz0}  # before opening date
            dup_row = dict(base0)
            dup_row["amount"] = round(float(base0["amount"]) + 1.0, 2)  # duplicate key

            anomalies = [(1, null_row), (2, neg_row), (3, early_row), (4, dup_row)]
            for offset, row in anomalies:
                pos = num_sales - offset
                if pos >= 1:
                    records[pos] = dict(row)

        sales_df = pd.DataFrame(records, columns=self.SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"]).dt.normalize()
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df

    def _make_sale(self, store_key, opening, today):
        span = max((today - opening).days, 0)
        offset = int(self._rng.integers(0, span + 1))
        trans_date = opening + pd.Timedelta(days=offset)
        biz = BUSINESS_GROUPS[int(self._rng.integers(len(BUSINESS_GROUPS)))]
        amount = round(float(self._rng.uniform(50.0, 5000.0)), 2)
        return {
            "trans_date": trans_date,
            "store_key": store_key,
            "amount": amount,
            "biz_id": biz,
        }

    # ------------------------------------------------------------------ #
    # Warehouse information table
    # ------------------------------------------------------------------ #
    def _generate_warehouse_table(self):
        return pd.DataFrame(
            [{"biz_id": biz, "git_repo": WAREHOUSE_REPOS[biz]} for biz in BUSINESS_GROUPS]
        )
