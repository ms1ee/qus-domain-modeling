"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store_df     - store dimension table
  * sales_df     - sales detail table (contains deliberate dirty records for cleansing)
  * warehouse_df - warehouse information table (biz_id -> git_repo)
"""

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Maison Verde",
    "Noble Tailor",
    "Crest Watch",
    "Velvet Home",
]

ORG_PATHS = [
    "Group/East/Shanghai",
    "Group/East/Hangzhou",
    "Group/North/Beijing",
    "Group/South/Shenzhen",
    "Group/West/Chengdu",
    "Group/Central/Wuhan",
]

PRIVATE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise Partner",
    "Online Linked",
]
VALID_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
OTHER_DOMAIN_TYPES = ["Franchise Partner", "Online Linked"]

NON_HIGH_VALUE_TYPES = ["Normal Value", "Low Value"]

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
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def _pick(self, options):
        return options[int(self.rng.integers(len(options)))]

    def generate_all_data(self, num_stores=10, num_sales=100):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        today = pd.Timestamp.now().normalize()

        biz_count = max(2, (num_stores + 1) // 2)
        biz_ids = [f"BIZ{i:03d}" for i in range(1, biz_count + 1)]
        warehouse_df = pd.DataFrame(
            {
                "biz_id": biz_ids,
                "git_repo": [f"warehouse-{i:03d}" for i in range(1, biz_count + 1)],
            },
            columns=WAREHOUSE_COLUMNS,
        )

        # ---------------- store dimension table ----------------
        store_records = []
        for i in range(num_stores):
            if i % 3 != 2:
                a_value_type = "High Value"
                if i == 0 or self.rng.random() < 0.85:
                    domain = self._pick(VALID_DOMAIN_TYPES)
                else:
                    domain = self._pick(OTHER_DOMAIN_TYPES)
            else:
                a_value_type = self._pick(NON_HIGH_VALUE_TYPES)
                domain = self._pick(PRIVATE_DOMAIN_TYPES)

            brand = None if self.rng.random() < 0.1 else self._pick(BRAND_NAMES)
            opening = today - pd.Timedelta(days=int(self.rng.integers(400, 1500)))

            store_records.append(
                {
                    "store_key": 1000 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self._pick(ORG_PATHS),
                    "private_domain_type": domain,
                    "a_value_type": a_value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(store_records, columns=STORE_COLUMNS)

        # ---------------- sales detail table ----------------
        sales_records = []
        for i in range(int(num_sales)):
            idx = i if i < num_stores else int(self.rng.integers(num_stores))
            store = store_records[idx]
            biz_id = biz_ids[idx % biz_count]

            span_days = max(1, (today - store["opening_date"]).days)
            trans_date = store["opening_date"] + pd.Timedelta(
                days=int(self.rng.integers(0, span_days))
            )
            amount = round(float(self.rng.uniform(50, 5000)), 2)

            r = self.rng.random()
            if r < 0.03:  # non-positive amount outliers
                amount = -amount if self.rng.random() < 0.5 else 0.0
            elif r < 0.06:  # missing amounts
                amount = np.nan
            elif r < 0.09:  # transactions before store opening
                trans_date = store["opening_date"] - pd.Timedelta(
                    days=int(self.rng.integers(1, 30))
                )

            record = {
                "trans_date": trans_date,
                "store_key": store["store_key"],
                "amount": amount,
                "biz_id": biz_id,
            }
            sales_records.append(record)
            if self.rng.random() < 0.05:  # duplicated records
                sales_records.append(dict(record))

        sales_df = pd.DataFrame(sales_records, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")

        return store_df, sales_df, warehouse_df
