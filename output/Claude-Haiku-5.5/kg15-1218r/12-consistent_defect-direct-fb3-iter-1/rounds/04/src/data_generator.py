"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames:
  * store dimension table   (store_key, store_id, brand_name, org_path,
                             private_domain_type, a_value_type, opening_date)
  * sales detail table      (trans_date, store_key, amount, biz_id)
  * warehouse information   (biz_id, git_repo)
"""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Velvet Timepiece",
    "Maison Noir",
    "Crystal Bloom",
]
PRIVATE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise Partner",
    "Online Affiliate",
]
A_VALUE_TYPES = ["High", "Medium", "Low"]
A_VALUE_PROBS = [0.4, 0.3, 0.3]
ORG_REGIONS = ["East", "West", "North", "South"]
BUSINESS_GROUPS = ["BG01", "BG02", "BG03", "BG04", "BG05"]

SALES_WINDOW_DAYS = 730
FORCED_HIGH_VALUE_SALES = 6
DUPLICATE_RATIO = 0.03
NULL_AMOUNT_RATIO = 0.03
OUTLIER_AMOUNT_RATIO = 0.02
OUTLIER_DATE_RATIO = 0.02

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
        self.rng = np.random.default_rng(seed)

    @staticmethod
    def _today():
        return pd.Timestamp(datetime.now().date())

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        today = self._today()
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            if i < 2:
                # Guarantee a couple of qualifying high-value stores.
                a_value_type = "High"
                private_domain_type = PRIVATE_DOMAIN_TYPES[i]
            else:
                a_value_type = str(self.rng.choice(A_VALUE_TYPES, p=A_VALUE_PROBS))
                private_domain_type = str(self.rng.choice(PRIVATE_DOMAIN_TYPES))

            if self.rng.random() < 0.05:
                brand_name = None  # missing brand, to be filled during cleansing
            else:
                brand_name = str(self.rng.choice(BRAND_NAMES))

            region = str(self.rng.choice(ORG_REGIONS))
            district = int(self.rng.integers(1, 6))
            org_path = f"HQ/{region}/District-{district}/Store-{store_key:04d}"
            opening_date = today - pd.Timedelta(days=int(self.rng.integers(400, 1001)))

            rows.append(
                {
                    "store_key": store_key,
                    "store_id": f"S{store_key:05d}",
                    "brand_name": brand_name,
                    "org_path": org_path,
                    "private_domain_type": private_domain_type,
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
                }
            )

        store_df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": BUSINESS_GROUPS,
                "git_repo": [f"wh-{b.lower()}" for b in BUSINESS_GROUPS],
            },
            columns=WAREHOUSE_COLUMNS,
        )

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        today = self._today()
        window_start = today - pd.Timedelta(days=SALES_WINDOW_DAYS)
        biz_ids = warehouse_df["biz_id"].tolist()
        store_keys = store_df["store_key"].tolist()
        openings = dict(zip(store_df["store_key"], store_df["opening_date"]))
        high_keys = store_df.loc[store_df["a_value_type"] == "High", "store_key"].tolist()

        records = []
        for k in range(num_sales):
            forced = k < FORCED_HIGH_VALUE_SALES and bool(high_keys)
            if forced:
                store_key = high_keys[k % len(high_keys)]
            else:
                store_key = store_keys[int(self.rng.integers(len(store_keys)))]

            opening = pd.Timestamp(openings[store_key])
            start = max(opening, window_start)
            span = max(0, (today - start).days)

            if not forced and self.rng.random() < OUTLIER_DATE_RATIO:
                # Abnormal record: transaction before the store opened.
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 60)))
            else:
                trans_date = start + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))

            if not forced:
                r = self.rng.random()
                if r < NULL_AMOUNT_RATIO:
                    amount = np.nan
                elif r < NULL_AMOUNT_RATIO + OUTLIER_AMOUNT_RATIO:
                    amount = round(-float(self.rng.uniform(0.0, 100.0)), 2)
                else:
                    amount = round(float(self.rng.uniform(50.0, 3000.0)), 2)
            else:
                amount = round(float(self.rng.uniform(50.0, 3000.0)), 2)

            biz_id = biz_ids[int(self.rng.integers(len(biz_ids)))]
            records.append(
                {
                    "trans_date": trans_date,
                    "store_key": store_key,
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

        sales_df = pd.DataFrame(records, columns=SALES_COLUMNS)

        # Inject duplicated transaction rows to exercise deduplication.
        n_dup = int(len(sales_df) * DUPLICATE_RATIO)
        if n_dup > 0:
            dups = sales_df.sample(
                n=n_dup, random_state=int(self.rng.integers(1, 2**31 - 1))
            )
            sales_df = pd.concat([sales_df, dups], ignore_index=True)

        sales_df = sales_df.sample(
            frac=1.0, random_state=int(self.rng.integers(1, 2**31 - 1))
        ).reset_index(drop=True)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = sales_df["amount"].astype(float)
        return sales_df
