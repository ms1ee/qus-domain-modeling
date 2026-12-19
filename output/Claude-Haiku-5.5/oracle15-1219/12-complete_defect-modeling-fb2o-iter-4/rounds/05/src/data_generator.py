"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Atelier",
    "Maison Orion",
    "Aurora Jewels",
    "Velvet Crest",
    "Noble Timber",
    "Crown & Co",
]

ORG_PATHS = [
    "Region East/City A/District 1",
    "Region East/City B/District 2",
    "Region West/City C/District 3",
    "Region North/City D/District 4",
]

PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "App Membership",
]

NON_HIGH_VALUE_TYPES = ["Medium Value", "Standard Value"]

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]

SALES_COLUMNS = ["trans_date", "store_key", "biz_id", "amount"]

WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=2024):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0 or num_sales <= 0:
            raise ValueError("num_stores and num_sales must be positive integers")

        self.rng = np.random.default_rng(self.seed)
        today = pd.Timestamp.now().normalize()

        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses(num_stores)
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            brand = BRAND_NAMES[int(self.rng.integers(len(BRAND_NAMES)))]
            if self.rng.random() < 0.05:
                brand = None  # simulate missing brand names
            # Deterministically make every even-indexed store a high-value store
            if i % 2 == 0:
                value_type = "High Value"
            else:
                value_type = NON_HIGH_VALUE_TYPES[int(self.rng.integers(len(NON_HIGH_VALUE_TYPES)))]
            opening = today - pd.Timedelta(days=int(self.rng.integers(900, 1500)))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": ORG_PATHS[int(self.rng.integers(len(ORG_PATHS)))],
                    "private_domain_type": PRIVATE_DOMAIN_TYPES[
                        int(self.rng.integers(len(PRIVATE_DOMAIN_TYPES)))
                    ],
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_warehouses(self, num_stores):
        num_groups = max(3, num_stores // 2)
        rows = [
            {"biz_id": f"BG{i + 1:03d}", "git_repo": f"WH-{i + 1:03d}"}
            for i in range(num_groups)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, num_sales, store_df, warehouse_df, today):
        biz_ids = warehouse_df["biz_id"].tolist()
        store_keys = store_df["store_key"].tolist()
        openings = store_df["opening_date"].tolist()

        rows = []
        while len(rows) < num_sales:
            # Occasionally duplicate the previous record to exercise deduplication
            if rows and self.rng.random() < 0.03:
                rows.append(dict(rows[-1]))
                continue

            idx = int(self.rng.integers(len(store_keys)))
            opening = pd.Timestamp(openings[idx])
            days_back = int(self.rng.integers(0, 1095))
            trans = today - pd.Timedelta(days=days_back)
            if trans < opening:
                trans = opening + pd.Timedelta(days=int(self.rng.integers(0, 30)))

            amount = round(float(self.rng.uniform(50.0, 8000.0)), 2)
            roll = self.rng.random()
            if roll < 0.02:
                amount = np.nan  # NULL amount
            elif roll < 0.04:
                amount = -abs(amount)  # non-positive amount
            elif roll < 0.06:
                # transaction earlier than store opening date
                trans = opening - pd.Timedelta(days=int(self.rng.integers(1, 60)))

            biz = biz_ids[int(self.rng.integers(len(biz_ids)))]
            rows.append(
                {
                    "trans_date": trans,
                    "store_key": store_keys[idx],
                    "biz_id": biz,
                    "amount": amount,
                }
            )
        return pd.DataFrame(rows[:num_sales], columns=SALES_COLUMNS)
