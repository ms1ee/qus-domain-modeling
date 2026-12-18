"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from datetime import datetime

import pandas as pd

HIGH_VALUE_TYPE = "High Value"
STANDARD_VALUE_TYPE = "Standard Value"
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
BRANDS = ["Luxe Atelier", "Aurora Jewels", "Maison Velour", "Crest Timepieces", "Noble Cashmere"]
BIZ_IDS = ["BG001", "BG002", "BG003", "BG004"]
WAREHOUSES = {
    "BG001": "wh-east",
    "BG002": "wh-west",
    "BG003": "wh-north",
    "BG004": "wh-south",
}

STORE_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path",
    "private_domain_type", "a_value_type", "opening_date",
]
SALES_COLUMNS = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Creates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        today = pd.Timestamp(datetime.now().date())

        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            key = i + 1
            slot = i % 3
            # Some brand names are left empty to exercise the missing-value handling.
            brand = None if i % 7 == 6 else BRANDS[i % len(BRANDS)]
            opening = today - pd.Timedelta(days=self._rng.randint(730, 1460))
            rows.append({
                "store_key": key,
                "store_id": f"S{key:05d}",
                "brand_name": brand,
                "org_path": f"Region{i % 3 + 1}/City{i % 5 + 1}/Store{key:05d}",
                "private_domain_type": PRIVATE_DOMAIN_TYPES[slot],
                "a_value_type": HIGH_VALUE_TYPE if slot != 2 else STANDARD_VALUE_TYPE,
                "opening_date": opening,
            })
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_warehouses(self):
        rows = [{"biz_id": b, "git_repo": WAREHOUSES[b]} for b in BIZ_IDS]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, num_sales, today):
        rows = []
        n_stores = len(store_df)
        for j in range(num_sales):
            store = store_df.iloc[j % n_stores]
            store_key = int(store["store_key"])
            biz_id = BIZ_IDS[store_key % len(BIZ_IDS)]
            opening = pd.Timestamp(store["opening_date"])
            span = max(1, (today - opening).days)
            trans_date = opening + pd.Timedelta(days=self._rng.randrange(span))
            amount = round(self._rng.uniform(50, 5000), 2)

            # Injected anomalies for cleansing logic.
            if j % 25 == 3:
                amount = None                      # NULL amount
            elif j % 25 == 7:
                amount = 0.0                       # non-positive amount
            elif j % 25 == 12:
                amount = -round(self._rng.uniform(10, 200), 2)
            if j % 25 == 17:
                trans_date = opening - pd.Timedelta(days=self._rng.randint(1, 60))  # before opening

            row = {
                "trans_date": trans_date,
                "store_key": store_key,
                "store_id": store["store_id"],
                "amount": amount,
                "biz_id": biz_id,
            }
            rows.append(row)
            if j % 20 == 5:
                rows.append(dict(row))             # duplicate record for deduplication
        sales_df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df
