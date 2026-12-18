"""Simulated multi-source data generator for high-value retail store analytics."""
from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Atelier",
    "Maison Verde",
    "Aurora Jewels",
    "Crest and Co",
    "Velvet Lane",
]

ORG_PATHS = [
    "Region East/City A/District 1",
    "Region East/City B/District 2",
    "Region West/City C/District 3",
    "Region North/City D/District 4",
]

PRIVATE_DOMAIN_TYPES = [
    "Membership Store",
    "Community Group",
    "Mini Program Store",
    "Live Stream Store",
    "Offline Only",
]

HIGH_VALUE_LABEL = "High Value"
OTHER_VALUE_TYPES = ["Mid Value", "Low Value"]
BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]

MAX_OPENING_OFFSET_DAYS = 1000
SALES_WINDOW_DAYS = 730
OUTLIER_RATE = 0.05
NULL_AMOUNT_RATE = 0.03
NONPOSITIVE_AMOUNT_RATE = 0.03
DUPLICATE_RATE = 0.05
MISSING_BRAND_RATE = 0.05


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self):
        self._rng = np.random.default_rng()

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")
        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, int(num_sales))
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        rng = self._rng
        today = pd.Timestamp(datetime.now().date())
        window_start = today - pd.Timedelta(days=SALES_WINDOW_DAYS)
        rows = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one relevant high-value store.
                brand = BRAND_NAMES[0]
                private_type = PRIVATE_DOMAIN_TYPES[0]
                a_value = HIGH_VALUE_LABEL
            else:
                if rng.random() < MISSING_BRAND_RATE:
                    brand = None
                else:
                    brand = BRAND_NAMES[int(rng.integers(len(BRAND_NAMES)))]
                private_type = PRIVATE_DOMAIN_TYPES[int(rng.integers(len(PRIVATE_DOMAIN_TYPES)))]
                if i % 2 == 0:
                    a_value = HIGH_VALUE_LABEL
                else:
                    a_value = OTHER_VALUE_TYPES[int(rng.integers(len(OTHER_VALUE_TYPES)))]
            offset = int(rng.integers(0, MAX_OPENING_OFFSET_DAYS))
            opening = (window_start - pd.Timedelta(days=offset)).normalize()
            rows.append({
                "store_key": f"SK{i + 1:04d}",
                "store_id": f"S{i + 1:03d}",
                "brand_name": brand,
                "org_path": ORG_PATHS[int(rng.integers(len(ORG_PATHS)))],
                "private_domain_type": private_type,
                "a_value_type": a_value,
                "opening_date": opening,
            })
        return pd.DataFrame(rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])

    def _generate_warehouses(self):
        return pd.DataFrame({
            "biz_id": BIZ_IDS,
            "git_repo": [f"retail-warehouse-{biz.lower()}" for biz in BIZ_IDS],
        })

    def _generate_sales(self, store_df, num_sales):
        rng = self._rng
        columns = ["store_key", "biz_id", "trans_date", "amount"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        today = pd.Timestamp(datetime.now().date())
        window_start = today - pd.Timedelta(days=SALES_WINDOW_DAYS)
        store_keys = store_df["store_key"].tolist()
        openings = pd.to_datetime(store_df["opening_date"]).tolist()
        n = len(store_keys)

        rows = []
        for j in range(num_sales):
            idx = j if j < n else int(rng.integers(n))
            opening = openings[idx]
            if rng.random() < OUTLIER_RATE:
                # Transaction earlier than the store opening date (outlier).
                trans = opening - pd.Timedelta(days=int(rng.integers(1, 31)))
            else:
                trans = window_start + pd.Timedelta(days=int(rng.integers(0, SALES_WINDOW_DAYS + 1)))

            r = rng.random()
            if r < NULL_AMOUNT_RATE:
                amount = None
            elif r < NULL_AMOUNT_RATE + NONPOSITIVE_AMOUNT_RATE:
                amount = round(-float(rng.uniform(0, 100)), 2)
            else:
                amount = round(float(rng.uniform(50, 3000)), 2)

            rows.append({
                "store_key": store_keys[idx],
                "biz_id": BIZ_IDS[int(rng.integers(len(BIZ_IDS)))],
                "trans_date": pd.Timestamp(trans).normalize(),
                "amount": amount,
            })

        # Create duplicate records by overwriting existing rows with copies of
        # other rows, so the total number of sales rows stays exactly num_sales.
        n_dup = int(round(num_sales * DUPLICATE_RATE))
        if n_dup > 0 and num_sales >= 2:
            sources = rng.integers(0, num_sales, size=n_dup)
            targets = rng.choice(num_sales, size=n_dup, replace=False)
            for src, dst in zip(sources, targets):
                if src != dst:
                    rows[int(dst)] = dict(rows[int(src)])

        return pd.DataFrame(rows, columns=columns).reset_index(drop=True)
