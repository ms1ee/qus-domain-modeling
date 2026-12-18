"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store_df     : store dimension table
  * sales_df     : sales detail table
  * warehouse_df : warehouse information table
The generator intentionally includes a small share of dirty records (NULL amounts,
non-positive amounts, transactions before store opening, duplicates) so that the
cleansing logic of the DataProcessor has something to work on.
"""

import random
from datetime import datetime

import pandas as pd

HIGH_VALUE_TYPE = "High Value"
OTHER_VALUE_TYPES = ["Standard Value", "Low Value"]
VALID_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
OTHER_PRIVATE_DOMAIN_TYPES = ["Mass Market", "Franchise Partner"]
BRANDS = [
    "Aurora Luxe",
    "Maison Verte",
    "Olympus Living",
    "Crescent Atelier",
    "Velvet Oak",
    None,  # simulates a missing brand name
]
ORG_PATHS = [
    "Group/East/Shanghai",
    "Group/North/Beijing",
    "Group/South/Shenzhen",
    "Group/West/Chengdu",
]
WAREHOUSE_REPOS = [
    "wh-east-01",
    "wh-north-02",
    "wh-south-03",
    "wh-west-04",
    "wh-central-05",
]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=None):
        self.seed = seed
        self.rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        now = datetime.now()
        store_df = self._generate_stores(num_stores, now)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, now)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, num_stores, now):
        rows = []
        for i in range(num_stores):
            if i % 3 == 0:
                value_type = HIGH_VALUE_TYPE
                private_type = VALID_PRIVATE_DOMAIN_TYPES[(i // 3) % 2]
            else:
                value_type = self.rng.choice(OTHER_VALUE_TYPES)
                private_type = self.rng.choice(OTHER_PRIVATE_DOMAIN_TYPES)
            opening = pd.Timestamp(now).normalize() - pd.Timedelta(
                days=self.rng.randint(400, 1000)
            )
            rows.append(
                {
                    "store_key": 1000 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": self.rng.choice(BRANDS),
                    "org_path": self.rng.choice(ORG_PATHS),
                    "private_domain_type": private_type,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(
            rows,
            columns=[
                "store_key",
                "store_id",
                "brand_name",
                "org_path",
                "private_domain_type",
                "a_value_type",
                "opening_date",
            ],
        )
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    # -------------------------------------------------------------- warehouses
    def _generate_warehouses(self):
        rows = []
        for j, repo in enumerate(WAREHOUSE_REPOS):
            rows.append({"biz_id": f"BIZ{j + 1:03d}", "git_repo": repo})
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    # ------------------------------------------------------------------- sales
    def _generate_sales(self, store_df, warehouse_df, num_sales, now):
        biz_ids = warehouse_df["biz_id"].tolist()
        store_records = store_df.to_dict("records")
        high_idx = [
            idx
            for idx, rec in enumerate(store_records)
            if rec["a_value_type"] == HIGH_VALUE_TYPE
        ]
        all_idx = list(range(len(store_records)))

        num_dirty = max(1, num_sales // 20) if num_sales >= 10 else 0
        num_clean = num_sales - num_dirty

        records = []
        for _ in range(num_clean):
            if high_idx and self.rng.random() < 0.8:
                pool = high_idx
            else:
                pool = all_idx
            store = store_records[self.rng.choice(pool)]
            records.append(self._make_sale(store, biz_ids, now))

        for _ in range(num_dirty):
            kind = self.rng.choice(["null", "negative", "early", "duplicate"])
            if kind == "duplicate":
                dup = dict(self.rng.choice(records))
                records.append(dup)
                continue
            store = store_records[self.rng.choice(all_idx)]
            rec = self._make_sale(store, biz_ids, now)
            if kind == "null":
                rec["amount"] = None
            elif kind == "negative":
                rec["amount"] = -abs(rec["amount"])
            else:  # early transaction before the opening date
                opening = pd.Timestamp(store["opening_date"]).normalize()
                rec["trans_date"] = opening - pd.Timedelta(days=self.rng.randint(1, 30))
            records.append(rec)

        sales_df = pd.DataFrame(
            records, columns=["trans_date", "store_key", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        sales_df["store_key"] = sales_df["store_key"].astype(int)
        return sales_df

    def _make_sale(self, store, biz_ids, now):
        opening = pd.Timestamp(store["opening_date"]).normalize()
        span = max(1, (pd.Timestamp(now).normalize() - opening).days - 1)
        offset = self.rng.randint(0, span)
        trans_date = opening + pd.Timedelta(days=offset)
        return {
            "trans_date": trans_date,
            "store_key": int(store["store_key"]),
            "amount": round(self.rng.uniform(50.0, 20000.0), 2),
            "biz_id": self.rng.choice(biz_ids),
        }
