"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store dimension table  (store_key, store_id, brand_name, org_path,
                            private_domain_type, a_value_type, opening_date)
  * sales detail table     (trans_date, store_key, amount, biz_id)
  * warehouse table        (biz_id, git_repo)

The sales table intentionally contains a few dirty records (NULL amounts,
non-positive amounts, transactions before the store opening date and exact
duplicates) so that the cleansing logic of the DataProcessor is exercised.
"""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    BRANDS = ["Luxe Avenue", "Maison Prime", "Aurora Boutique", "Crown Jewel", "Velvet Oak"]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    HIGH_VALUE_DOMAINS = ["Headquarters Direct", "Regional Focus"]
    OTHER_DOMAINS = ["Franchise Standard", "Mall Partner"]
    OTHER_VALUE_TYPES = ["Normal Value", "Low Value"]
    BIZ_WAREHOUSES = [
        ("BG01", "wh-east-01"),
        ("BG02", "wh-north-02"),
        ("BG03", "wh-south-03"),
        ("BG04", "wh-west-04"),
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
    SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed=20240101):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(int(num_stores), 0)
        num_sales = max(int(num_sales), 0)
        today = pd.Timestamp(datetime.now().date())

        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, num_sales, today)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            # Even-indexed stores are High Value so that the filtered data is never empty.
            if i % 2 == 0:
                value_type = "High Value"
                domain = self.HIGH_VALUE_DOMAINS[(i // 2) % len(self.HIGH_VALUE_DOMAINS)]
            else:
                value_type = self.OTHER_VALUE_TYPES[(i // 2) % len(self.OTHER_VALUE_TYPES)]
                domain = self.OTHER_DOMAINS[i % len(self.OTHER_DOMAINS)]

            # Some brand names are left empty to exercise the missing-value handling.
            brand = None if i % 5 == 4 else self.BRANDS[i % len(self.BRANDS)]
            opening = today - pd.Timedelta(days=int(self._rng.integers(400, 1500)))

            rows.append(
                {
                    "store_key": store_key,
                    "store_id": f"ST{store_key:04d}",
                    "brand_name": brand,
                    "org_path": self.ORG_PATHS[i % len(self.ORG_PATHS)],
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=self.STORE_COLUMNS)

    def _generate_sales(self, store_df, num_sales, today):
        if store_df.empty or num_sales == 0:
            return pd.DataFrame(columns=self.SALES_COLUMNS)

        keys = store_df["store_key"].tolist()
        openings = pd.to_datetime(store_df["opening_date"]).tolist()
        biz_ids = [biz for biz, _ in self.BIZ_WAREHOUSES]

        rows = []
        for j in range(num_sales):
            idx = int(self._rng.integers(0, len(keys)))
            opening = openings[idx]
            span = max((today - opening).days, 1)
            trans = opening + pd.Timedelta(days=int(self._rng.integers(0, span)))
            amount = round(float(self._rng.uniform(100, 8000)), 2)
            biz = biz_ids[int(self._rng.integers(0, len(biz_ids)))]

            # Inject dirty records for cleansing.
            if j % 25 == 7:
                amount = np.nan                       # NULL amount
            elif j % 17 == 3:
                amount = -amount                      # non-positive amount
            if j % 23 == 11:
                trans = opening - pd.Timedelta(days=int(self._rng.integers(5, 60)))  # before opening

            row = {
                "trans_date": trans,
                "store_key": keys[idx],
                "amount": amount,
                "biz_id": biz,
            }
            rows.append(row)
            if j % 31 == 19:
                rows.append(dict(row))                # exact duplicate record

        return pd.DataFrame(rows, columns=self.SALES_COLUMNS)

    def _generate_warehouses(self):
        return pd.DataFrame(self.BIZ_WAREHOUSES, columns=self.WAREHOUSE_COLUMNS)
