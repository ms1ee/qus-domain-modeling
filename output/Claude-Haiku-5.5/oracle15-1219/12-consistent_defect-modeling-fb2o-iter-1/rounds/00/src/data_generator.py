"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = ["Luxe Atelier", "Maison Orient", "Crystal Bay", "Aurora Jewels", "Velvet Oak"]
REGIONS = ["East", "West", "South"]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
WAREHOUSE_ROWS = [
    ("BIZ001", "repo-north-ops"),
    ("BIZ002", "repo-south-ops"),
    ("BIZ003", "repo-west-ops"),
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
SALES_COLUMNS = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouse()
        sales_df = self._generate_sales(store_df, warehouse_df, int(num_sales), today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        start = pd.Timestamp("2020-01-01")
        end = pd.Timestamp("2022-12-31")
        span = (end - start).days
        rows = []
        for i in range(max(num_stores, 0)):
            opening = start + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    # One high-value store has a missing brand to exercise cleansing.
                    "brand_name": None if i == 3 else BRANDS[i % len(BRANDS)],
                    "org_path": (
                        f"Group-{i % 2 + 1}/Region-{REGIONS[i % len(REGIONS)]}/Store-{i + 1:04d}"
                    ),
                    "private_domain_type": PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)],
                    "a_value_type": "High Value" if i % 3 != 2 else "Medium Value",
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouse(self):
        return pd.DataFrame(WAREHOUSE_ROWS, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, stores, warehouse, num_sales, today):
        if stores.empty or warehouse.empty or num_sales <= 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        biz_ids = warehouse["biz_id"].tolist()
        rows = []
        for j in range(num_sales):
            store = stores.iloc[j % len(stores)]
            rows.append(self._make_sale(store, today, biz_ids))

        dirty = self._make_dirty_records(stores, rows, today, biz_ids)
        sales = pd.DataFrame(rows + dirty, columns=SALES_COLUMNS)
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"])
        return sales

    def _make_sale(self, store, today, biz_ids):
        opening = pd.Timestamp(store["opening_date"])
        span = max((today - opening).days, 0)
        day = opening + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
        amount = round(float(self.rng.uniform(50, 1500)), 2)
        biz = biz_ids[int(self.rng.integers(0, len(biz_ids)))]
        return {
            "trans_date": day,
            "store_key": store["store_key"],
            "store_id": store["store_id"],
            "amount": amount,
            "biz_id": biz,
        }

    def _make_dirty_records(self, stores, valid_rows, today, biz_ids):
        """Inject NULL, non-positive, pre-opening and duplicate records for cleansing."""
        dirty = []
        store = stores.iloc[0]

        null_rec = self._make_sale(store, today, biz_ids)
        null_rec["amount"] = np.nan
        dirty.append(null_rec)

        negative_rec = self._make_sale(store, today, biz_ids)
        negative_rec["amount"] = -25.0
        dirty.append(negative_rec)

        zero_rec = self._make_sale(store, today, biz_ids)
        zero_rec["amount"] = 0.0
        dirty.append(zero_rec)

        early_rec = self._make_sale(store, today, biz_ids)
        early_rec["trans_date"] = pd.Timestamp(store["opening_date"]) - pd.Timedelta(days=15)
        early_rec["amount"] = 300.0
        dirty.append(early_rec)

        if valid_rows:
            dirty.append(dict(valid_rows[0]))  # exact duplicate
        return dirty
