"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store dimension table  (store_key, store_id, brand_name, org_path,
                            private_domain_type, a_value_type, opening_date)
  * sales detail table     (trans_date, store_key, store_id, amount, biz_id)
  * warehouse table        (biz_id, git_repo)

A small share of the sales rows is intentionally dirty (NULL amounts,
non-positive amounts, dates before the store opening date, exact duplicates)
so that the cleansing steps of the pipeline have something to remove.
"""

import random
from datetime import datetime

import pandas as pd


BRANDS = [
    "Luxe Atelier",
    "Crown Jewels",
    "Maison Aurora",
    "Velvet Oak",
    "Azure Couture",
    "Ember & Co",
]

CITIES_BY_REGION = {
    "East China": ["Shanghai", "Hangzhou"],
    "South China": ["Shenzhen", "Guangzhou"],
    "North China": ["Beijing", "Tianjin"],
    "West China": ["Chengdu", "Xi'an"],
}

PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
NON_HIGH_VALUE_TYPES = ["Normal", "Low"]
HIGH_VALUE_LABEL = "High Value"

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
    """Creates simulated store, sales and warehouse tables."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        today = pd.Timestamp(datetime.now().date())

        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses(num_stores)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Store dimension
    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            key = i + 1
            if i == 0:
                # Guarantee at least one fully valid high-value store.
                a_type = HIGH_VALUE_LABEL
                private_domain = "Headquarters Direct"
                brand = self._rng.choice(BRANDS)
            else:
                a_type = HIGH_VALUE_LABEL if self._rng.random() < 0.7 else self._rng.choice(NON_HIGH_VALUE_TYPES)
                private_domain = self._rng.choice(PRIVATE_DOMAIN_TYPES)
                # Some brand names are missing on purpose (filled during cleansing).
                brand = None if self._rng.random() < 0.1 else self._rng.choice(BRANDS)

            region = self._rng.choice(list(CITIES_BY_REGION.keys()))
            city = self._rng.choice(CITIES_BY_REGION[region])
            org_path = f"{region}/{city}/Store-{key:04d}"
            opening = today - pd.Timedelta(days=self._rng.randint(400, 900))

            rows.append(
                {
                    "store_key": key,
                    "store_id": f"S{key:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_domain,
                    "a_value_type": a_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    # ------------------------------------------------------------------ #
    # Warehouse dimension
    # ------------------------------------------------------------------ #
    def _generate_warehouses(self, num_stores):
        count = max(2, num_stores // 3 + 1)
        rows = [
            {"biz_id": f"BIZ{idx:03d}", "git_repo": f"wh-{idx:02d}-repo"}
            for idx in range(1, count + 1)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    # ------------------------------------------------------------------ #
    # Sales detail
    # ------------------------------------------------------------------ #
    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        store_records = store_df.to_dict("records")
        warehouse_ids = warehouse_df["biz_id"].tolist()
        earliest_window = today - pd.Timedelta(days=730)
        end_date = today - pd.Timedelta(days=1)
        num_stores = len(store_records)

        rows = []
        for i in range(num_sales):
            store = store_records[i % num_stores]
            start = max(store["opening_date"], earliest_window)
            span = max((end_date - start).days, 0)
            trans = start + pd.Timedelta(days=self._rng.randint(0, span))
            amount = round(self._rng.uniform(500.0, 15000.0), 2)
            biz_id = self._rng.choice(warehouse_ids)

            dirty_candidate = i >= num_stores  # keep the first cycle clean
            if dirty_candidate:
                r = self._rng.random()
                if r < 0.05:
                    amount = None
                elif r < 0.08:
                    amount = -abs(amount)
                elif r < 0.11:
                    trans = store["opening_date"] - pd.Timedelta(days=5)

            row = {
                "trans_date": trans,
                "store_key": store["store_key"],
                "store_id": store["store_id"],
                "amount": amount,
                "biz_id": biz_id,
            }
            rows.append(row)

            if dirty_candidate and self._rng.random() < 0.03:
                rows.append(dict(row))  # exact duplicate record

        return pd.DataFrame(rows, columns=SALES_COLUMNS)
