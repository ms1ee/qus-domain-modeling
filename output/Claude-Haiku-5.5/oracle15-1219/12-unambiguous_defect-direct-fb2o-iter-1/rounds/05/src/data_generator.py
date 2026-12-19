import random
from datetime import datetime

import numpy as np
import pandas as pd

from data_processor import HIGH_VALUE_LABEL, RELEVANT_PRIVATE_DOMAIN_TYPES

BRANDS = ["Luxe Avenue", "Maison Prime", "Aurora Jewelry", "Velvet Watch Co", "Noble Leather"]
PRIVATE_DOMAIN_TYPES = RELEVANT_PRIVATE_DOMAIN_TYPES + ["Community Group", "Standalone App"]
REGIONS = ["North", "South", "East", "West"]
BUSINESS_GROUPS = ["BG001", "BG002", "BG003", "BG004"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self._np_rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")
        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, int(num_sales))
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    def _generate_stores(self, n):
        today = pd.Timestamp(datetime.now().date())
        rows = []
        for i in range(n):
            key = i + 1
            store_id = f"ST{key:05d}"
            brand = None if self._rng.random() < 0.1 else self._rng.choice(BRANDS)
            region = self._rng.choice(REGIONS)
            org_path = f"HQ/{region}/City{self._rng.randint(1, 5)}/{store_id}"

            is_high = (i % 2 == 0)
            value_type = HIGH_VALUE_LABEL if is_high else "Normal Value"
            if i == 0:
                private_type = RELEVANT_PRIVATE_DOMAIN_TYPES[0]
            elif is_high and self._rng.random() < 0.8:
                private_type = self._rng.choice(RELEVANT_PRIVATE_DOMAIN_TYPES)
            else:
                private_type = self._rng.choice(PRIVATE_DOMAIN_TYPES)

            opening = today - pd.Timedelta(days=self._rng.randint(730, 1825))
            rows.append({
                "store_key": key,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_type,
                "a_value_type": value_type,
                "opening_date": opening,
            })
        return pd.DataFrame(rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])

    def _generate_warehouses(self):
        rows = [{"biz_id": bg, "git_repo": f"wh-{bg.lower()}"} for bg in BUSINESS_GROUPS]
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_sales(self, store_df, num_sales):
        today = pd.Timestamp(datetime.now().date())
        keys = store_df["store_key"].tolist()
        openings = dict(zip(store_df["store_key"], store_df["opening_date"]))
        rows = []

        for i in range(num_sales):
            # First record always belongs to the first (high-value) store
            key = keys[0] if i == 0 else self._rng.choice(keys)
            opening = openings[key]
            span = max(1, (today - pd.Timedelta(days=1) - opening).days)
            trans = opening + pd.Timedelta(days=self._rng.randint(0, span))
            amount = round(self._rng.uniform(100, 20000), 2)
            biz = self._rng.choice(BUSINESS_GROUPS)

            if i > 0:
                r = self._rng.random()
                if r < 0.05:
                    amount = -amount                     # negative outlier
                elif r < 0.08:
                    amount = 0.0                         # zero outlier
                elif r < 0.11:
                    amount = None                        # NULL amount
                elif r < 0.14:
                    trans = opening - pd.Timedelta(days=self._rng.randint(1, 60))  # before opening
                elif r < 0.18 and rows:
                    rows.append(dict(rows[-1]))          # duplicate record
                    continue

            rows.append({
                "trans_date": trans,
                "store_key": key,
                "amount": amount,
                "biz_id": biz,
            })

        return pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])
