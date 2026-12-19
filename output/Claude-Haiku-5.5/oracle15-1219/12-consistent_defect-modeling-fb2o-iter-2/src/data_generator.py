"""Simulated multi-source data generation for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_LABEL = "High Value"
LOWER_VALUE_LABELS = ["Medium Value", "Low Value"]
ALLOWED_HIGH_VALUE_DOMAINS = ["Headquarters Direct", "Regional Focus"]
ALL_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
BRAND_NAMES = [
    "Luxora",
    "Maison Velt",
    "Aurelle",
    "Crestline",
    "Noble Ember",
    "Serene Atelier",
]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/East/Nanjing",
    "HQ/West/Chengdu",
    "HQ/South/Shenzhen",
    "HQ/North/Beijing",
]
WAREHOUSES = [
    ("BIZ001", "repo-east-01"),
    ("BIZ002", "repo-west-02"),
    ("BIZ003", "repo-south-03"),
    ("BIZ004", "repo-north-04"),
]
HISTORY_DAYS = 730
MIN_STORE_AGE_DAYS = 365 * 2
MAX_STORE_AGE_DAYS = 365 * 5
BRAND_MISSING_RATE = 0.08
PRE_OPENING_RATE = 0.03
MISSING_AMOUNT_RATE = 0.03
INVALID_AMOUNT_RATE = 0.02
DUPLICATE_RATE = 0.03
ELIGIBLE_SALES_SHARE = 0.7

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

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 0 or num_sales < 0:
            raise ValueError("num_stores and num_sales must be non-negative")
        self.rng = np.random.default_rng(self.seed)
        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _choice(self, seq):
        return seq[int(self.rng.integers(len(seq)))]

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            if i % 2 == 0:
                a_value_type = HIGH_VALUE_LABEL
                private_domain = self._choice(ALLOWED_HIGH_VALUE_DOMAINS)
            elif self.rng.random() < 0.2:
                a_value_type = HIGH_VALUE_LABEL
                private_domain = self._choice(ALL_PRIVATE_DOMAIN_TYPES)
            else:
                a_value_type = self._choice(LOWER_VALUE_LABELS)
                private_domain = self._choice(ALL_PRIVATE_DOMAIN_TYPES)
            if self.rng.random() < BRAND_MISSING_RATE:
                brand = None
            else:
                brand = self._choice(BRAND_NAMES)
            age_days = int(self.rng.integers(MIN_STORE_AGE_DAYS, MAX_STORE_AGE_DAYS + 1))
            rows.append({
                "store_key": f"SK{i + 1:05d}",
                "store_id": f"S{i + 1:04d}",
                "brand_name": brand,
                "org_path": self._choice(ORG_PATHS),
                "private_domain_type": private_domain,
                "a_value_type": a_value_type,
                "opening_date": today - pd.Timedelta(days=age_days),
            })
        store_df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_warehouses(self):
        return pd.DataFrame(WAREHOUSES, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, num_sales, today):
        if store_df.empty or num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        records = store_df.to_dict("records")
        eligible = [
            idx for idx, s in enumerate(records)
            if s["a_value_type"] == HIGH_VALUE_LABEL
            and s["private_domain_type"] in ALLOWED_HIGH_VALUE_DOMAINS
        ]
        biz_ids = [wh[0] for wh in WAREHOUSES]

        rows = []
        for _ in range(num_sales):
            if eligible and self.rng.random() < ELIGIBLE_SALES_SHARE:
                store = records[self._choice(eligible)]
            else:
                store = records[int(self.rng.integers(len(records)))]

            opening = pd.Timestamp(store["opening_date"])
            start = max(opening, today - pd.Timedelta(days=HISTORY_DAYS))
            span = max((today - start).days, 0)
            trans = start + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            if self.rng.random() < PRE_OPENING_RATE:
                trans = opening - pd.Timedelta(days=int(self.rng.integers(1, 60)))

            amount = round(float(self.rng.uniform(50.0, 3000.0)), 2)
            r = self.rng.random()
            if r < MISSING_AMOUNT_RATE:
                amount = np.nan
            elif r < MISSING_AMOUNT_RATE + INVALID_AMOUNT_RATE:
                amount = 0.0 if self.rng.random() < 0.5 else -amount

            rows.append({
                "trans_date": trans,
                "store_key": store["store_key"],
                "store_id": store["store_id"],
                "amount": amount,
                "biz_id": self._choice(biz_ids),
            })

        sales_df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        n_dup = max(1, int(round(DUPLICATE_RATE * len(sales_df))))
        dup_idx = self.rng.integers(0, len(sales_df), size=n_dup)
        sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx].copy()], ignore_index=True)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = sales_df["amount"].astype(float)
        return sales_df
