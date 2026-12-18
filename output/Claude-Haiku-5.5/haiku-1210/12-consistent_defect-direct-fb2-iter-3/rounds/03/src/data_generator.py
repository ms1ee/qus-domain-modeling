"""Simulated multi-source data generation for high-value retail store analytics."""

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Aurora Jewels",
    "Lumina Watches",
    "Velvet Atelier",
    "Crown Leather",
    "Serene Cosmetics",
    "Noble Timepieces",
]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/East/Hangzhou",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
A_VALUE_TYPES = ["High", "Medium", "Low"]
NUM_BUSINESS_GROUPS = 3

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
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames.

        The first store is always a clean high-value store with a valid private
        domain type and the first five sales belong to it, so that the pipeline
        always yields a non-empty result for a non-trivial configuration.
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp.now().normalize()
        warehouse_df = self._build_warehouses()
        store_df = self._build_stores(num_stores, today)
        sales_df = self._build_sales(
            store_df, warehouse_df["biz_id"].tolist(), num_sales, today
        )
        return store_df, sales_df, warehouse_df

    def _pick(self, options):
        return options[int(self._rng.integers(0, len(options)))]

    def _build_warehouses(self):
        biz_ids = [f"BG{i:03d}" for i in range(1, NUM_BUSINESS_GROUPS + 1)]
        git_repos = [f"wh-{i:02d}" for i in range(1, NUM_BUSINESS_GROUPS + 1)]
        return pd.DataFrame(
            {"biz_id": biz_ids, "git_repo": git_repos}, columns=WAREHOUSE_COLUMNS
        )

    def _build_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            if i == 0:
                a_value_type = "High"
                private_domain = "Headquarters Direct"
                brand = BRAND_NAMES[0]
            else:
                a_value_type = self._pick(A_VALUE_TYPES)
                private_domain = self._pick(PRIVATE_DOMAIN_TYPES)
                brand = None if self._rng.random() < 0.08 else self._pick(BRAND_NAMES)
            opening_date = today - pd.Timedelta(days=int(self._rng.integers(730, 1461)))
            rows.append(
                {
                    "store_key": 1001 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self._pick(ORG_PATHS),
                    "private_domain_type": private_domain,
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _build_sales(self, store_df, biz_ids, num_sales, today):
        if num_sales == 0 or store_df.empty:
            return pd.DataFrame(columns=SALES_COLUMNS)

        store_positions = self._rng.integers(0, len(store_df), size=num_sales)
        if num_sales >= 5:
            store_positions[:5] = 0

        keys = store_df["store_key"].tolist()
        ids = store_df["store_id"].tolist()
        openings = store_df["opening_date"].tolist()

        records = []
        for pos in store_positions:
            pos = int(pos)
            clean = pos == 0  # the guaranteed high-value store stays clean
            opening = openings[pos]
            span = max((today - opening).days, 0)
            trans_date = opening + pd.Timedelta(days=int(self._rng.integers(0, span + 1)))
            amount = round(float(self._rng.uniform(100.0, 3000.0)), 2)
            biz_id = self._pick(biz_ids)

            if not clean:
                roll = self._rng.random()
                if roll < 0.03:
                    amount = None  # NULL amount
                elif roll < 0.05:
                    amount = -amount  # abnormal non-positive amount
                elif roll < 0.07:
                    # transaction before the store opening date
                    trans_date = opening - pd.Timedelta(days=int(self._rng.integers(1, 31)))

            record = {
                "trans_date": trans_date,
                "store_key": keys[pos],
                "store_id": ids[pos],
                "amount": amount,
                "biz_id": biz_id,
            }
            records.append(record)
            if not clean and self._rng.random() < 0.03:
                records.append(dict(record))  # duplicated record

        return pd.DataFrame(records, columns=SALES_COLUMNS)
