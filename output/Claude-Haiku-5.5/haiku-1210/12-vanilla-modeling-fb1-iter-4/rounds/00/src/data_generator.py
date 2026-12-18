"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store dimension table  (store_key, store_id, brand_name, org_path,
                            private_domain_type, a_value_type, opening_date)
  * sales detail table     (trans_date, store_key, store_id, amount, biz_id)
  * warehouse table        (biz_id, git_repo)

The generator deliberately injects a small amount of dirty data (missing
brand names, NULL / non-positive amounts, transactions before the opening
date, duplicated rows) so that the cleansing steps of the pipeline have
something to remove.
"""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

HIGH_VALUE = "High Value"
A_VALUE_TYPES_OTHER = ["Normal Value", "Low Value"]
HIGH_VALUE_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
OTHER_PRIVATE_DOMAIN_TYPES = ["Franchise Partner", "Online Community"]
BRAND_NAMES = [
    "Luxe Atelier",
    "Maison Orient",
    "Aurora Jewels",
    "Velvet Crest",
    "Noble Timber",
]
ORG_REGIONS = ["East China", "North China", "South China", "West China"]
BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
GIT_REPOS = ["wh-east-01", "wh-north-02", "wh-south-03", "wh-west-04", "wh-central-05"]

HISTORY_DAYS = 730          # transactions are spread over the last two years
MIN_OPENING_AGE_DAYS = 900  # stores opened at least this long ago
MAX_OPENING_AGE_DAYS = 1500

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
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self):
        self._rng = np.random.default_rng()

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df).

        num_stores: number of store dimension records to create.
        num_sales:  number of sales detail records to create (dirty
                    duplicate rows may add a few extra records).
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be a non-negative integer")

        today = datetime.now().date()
        store_df = self._generate_store_table(num_stores, today)
        warehouse_df = self._generate_warehouse_table()
        sales_df = self._generate_sales_table(store_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ helpers
    def _pick(self, options):
        return options[int(self._rng.integers(0, len(options)))]

    # ------------------------------------------------------------- store table
    def _generate_store_table(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            # Every third store (starting with the first) is a High Value store,
            # so that the filtered workflow always has data to work with.
            if i % 3 == 0:
                a_value_type = HIGH_VALUE
                private_domain = HIGH_VALUE_PRIVATE_DOMAIN_TYPES[
                    (i // 3) % len(HIGH_VALUE_PRIVATE_DOMAIN_TYPES)
                ]
            else:
                a_value_type = self._pick(A_VALUE_TYPES_OTHER)
                private_domain = self._pick(
                    HIGH_VALUE_PRIVATE_DOMAIN_TYPES + OTHER_PRIVATE_DOMAIN_TYPES
                )

            brand_name = self._pick(BRAND_NAMES)
            if self._rng.random() < 0.05:
                brand_name = None  # dirty: missing brand

            region = self._pick(ORG_REGIONS)
            branch = f"Branch {int(self._rng.integers(1, 8))}"
            opening_offset = int(
                self._rng.integers(MIN_OPENING_AGE_DAYS, MAX_OPENING_AGE_DAYS + 1)
            )
            opening_date = today - timedelta(days=opening_offset)

            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand_name,
                    "org_path": f"Retail Group/{region}/{branch}",
                    "private_domain_type": private_domain,
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    # --------------------------------------------------------- warehouse table
    def _generate_warehouse_table(self):
        return pd.DataFrame(
            {"biz_id": BIZ_IDS, "git_repo": GIT_REPOS}, columns=WAREHOUSE_COLUMNS
        )

    # ------------------------------------------------------------ sales table
    def _generate_sales_table(self, store_df, num_sales, today):
        if num_sales == 0 or store_df.empty:
            return pd.DataFrame(columns=SALES_COLUMNS)

        start = today - timedelta(days=HISTORY_DAYS)
        store_keys = store_df["store_key"].tolist()
        store_ids = store_df["store_id"].tolist()
        openings = store_df["opening_date"].tolist()
        num_stores = len(store_keys)

        # Spread sales evenly across stores, then shuffle the order.
        assignment = self._rng.permutation(np.arange(num_sales) % num_stores)

        rows = []
        for idx in assignment:
            idx = int(idx)
            trans_date = start + timedelta(
                days=int(self._rng.integers(0, HISTORY_DAYS + 1))
            )
            amount = round(float(self._rng.uniform(50.0, 2000.0)), 2)
            biz_id = self._pick(BIZ_IDS)

            roll = self._rng.random()
            if roll < 0.02:
                amount = None  # dirty: NULL amount
            elif roll < 0.04:
                amount = round(-abs(amount) * 0.1, 2)  # dirty: non-positive amount
            elif roll < 0.06:
                # dirty: transaction earlier than store opening date
                trans_date = openings[idx] - timedelta(
                    days=int(self._rng.integers(1, 30))
                )

            row = {
                "trans_date": trans_date,
                "store_key": store_keys[idx],
                "store_id": store_ids[idx],
                "amount": amount,
                "biz_id": biz_id,
            }
            rows.append(row)

            if self._rng.random() < 0.03:
                rows.append(dict(row))  # dirty: duplicate record

        return pd.DataFrame(rows, columns=SALES_COLUMNS)
