"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store dimension table  (store_key, store_id, brand_name, org_path,
                            private_domain_type, a_value_type, opening_date)
  * sales detail table     (trans_date, store_key, amount, biz_id)
  * warehouse table        (biz_id, git_repo)

The generated data deliberately contains a few dirty records (missing brand
names, NULL / non-positive amounts, transactions before the opening date and
duplicated rows) so that the cleansing logic of the DataProcessor is exercised.
"""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Maison Orchid",
        "Aurora Jewels",
        "Velvet Crest",
        "Noble Timber",
        "Sable & Co",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/South/Shenzhen",
        "HQ/North/Beijing",
        "HQ/West/Chengdu",
    ]
    QUALIFYING_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
    OTHER_DOMAIN_TYPES = ["Franchise Partner", "Online Affiliate"]
    NON_HIGH_VALUE_TYPES = ["Medium Value", "Low Value"]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]

    SALES_WINDOW_DAYS = 540
    OPENING_LEAD_DAYS = 1000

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

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))

        rng = np.random.default_rng(self.seed)
        today = pd.Timestamp(datetime.now().date())
        window_start = today - pd.Timedelta(days=self.SALES_WINDOW_DAYS)

        store_df = self._build_store_table(num_stores, today, rng)
        sales_df = self._build_sales_table(store_df, num_sales, window_start, rng)
        warehouse_df = self._build_warehouse_table()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Table builders
    # ------------------------------------------------------------------ #
    def _build_store_table(self, num_stores, today, rng):
        records = []
        for i in range(num_stores):
            store_key = i + 1
            store_id = f"S{store_key:04d}"

            if i % 3 != 2:
                a_value_type = "High Value"
                if i % 5 == 4:
                    domain = self.OTHER_DOMAIN_TYPES[0]  # filtered out later
                else:
                    domain = self.QUALIFYING_DOMAIN_TYPES[i % 2]
            else:
                a_value_type = self.NON_HIGH_VALUE_TYPES[
                    int(rng.integers(len(self.NON_HIGH_VALUE_TYPES)))
                ]
                pool = self.QUALIFYING_DOMAIN_TYPES + self.OTHER_DOMAIN_TYPES
                domain = pool[int(rng.integers(len(pool)))]

            # Simulate missing brand names for some stores.
            brand = None if i % 4 == 3 else self.BRANDS[i % len(self.BRANDS)]
            org_path = self.ORG_PATHS[i % len(self.ORG_PATHS)]
            lead = self.OPENING_LEAD_DAYS + int(rng.integers(0, 365))
            opening_date = today - pd.Timedelta(days=lead)

            records.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain,
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
                }
            )

        store_df = pd.DataFrame(records, columns=self.STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _build_sales_table(self, store_df, num_sales, window_start, rng):
        rows = []
        num_stores = len(store_df)
        window_days = self.SALES_WINDOW_DAYS

        for j in range(num_sales):
            store = store_df.iloc[j % num_stores]
            trans_date = window_start + pd.Timedelta(
                days=int(rng.integers(0, window_days + 1))
            )
            amount = round(float(rng.uniform(50.0, 8000.0)), 2)
            biz_id = self.BIZ_IDS[int(rng.integers(len(self.BIZ_IDS)))]

            # Injected dirty data.
            if j % 17 == 3:
                amount = np.nan  # NULL amount
            elif j % 29 == 5:
                amount = -abs(amount)  # non-positive amount
            if j % 23 == 7:
                trans_date = pd.Timestamp(store["opening_date"]) - pd.Timedelta(days=5)

            row = {
                "trans_date": trans_date,
                "store_key": int(store["store_key"]),
                "amount": amount,
                "biz_id": biz_id,
            }
            rows.append(row)

            # Duplicated record with identical composite key.
            if j % 19 == 18:
                rows.append(dict(row))

        sales_df = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["store_key"] = sales_df["store_key"].astype("int64")
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df

    def _build_warehouse_table(self):
        rows = []
        for k, biz_id in enumerate(self.BIZ_IDS):
            rows.append(
                {
                    "biz_id": biz_id,
                    "git_repo": f"git.retail.local/store-repo-{k + 1:02d}",
                }
            )
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)
