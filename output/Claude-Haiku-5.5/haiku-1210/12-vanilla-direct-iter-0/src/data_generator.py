"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames:
  * store dimension table  (store_key, store_id, brand_name, org_path,
                            private_domain_type, a_value_type, opening_date)
  * sales detail table     (trans_date, store_key, amount, biz_id)
  * warehouse table        (biz_id, git_repo)
"""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]
    BRANDS = ["Luxora", "Aurelle", "Noble Crest", "Maison Vel", "Prestige Lane"]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    NON_HIGH_VALUE_TYPES = ["Standard Value", "Mid Value"]

    MISSING_BRAND_PROB = 0.10
    HIGH_VALUE_PROB = 0.50
    BAD_SALES_PROB = 0.05
    DUPLICATE_SALES_PROB = 0.05

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    # ------------------------------------------------------------------ #
    # public API
    # ------------------------------------------------------------------ #
    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        now = pd.Timestamp(datetime.now())
        store_df = self._generate_stores(int(num_stores), now)
        sales_df = self._generate_sales(store_df, int(num_sales), now)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # helpers
    # ------------------------------------------------------------------ #
    def _pick(self, seq):
        return seq[int(self.rng.integers(len(seq)))]

    def _generate_stores(self, num_stores, now):
        rows = []
        for i in range(num_stores):
            days_open = int(self.rng.integers(365, 1095))
            opening = now.normalize() - pd.Timedelta(days=days_open)

            # store 0 is always a high-value, headquarters-direct store so the
            # generated dataset always contains at least one qualifying store
            if i == 0:
                is_high = True
                private_type = "Headquarters Direct"
            else:
                is_high = self.rng.random() < self.HIGH_VALUE_PROB
                private_type = self._pick(self.PRIVATE_DOMAIN_TYPES)

            a_value_type = "High Value" if is_high else self._pick(self.NON_HIGH_VALUE_TYPES)
            brand = None if self.rng.random() < self.MISSING_BRAND_PROB else self._pick(self.BRANDS)

            rows.append({
                "store_key": i + 1,
                "store_id": f"S{i + 1:04d}",
                "brand_name": brand,
                "org_path": self._pick(self.ORG_PATHS),
                "private_domain_type": private_type,
                "a_value_type": a_value_type,
                "opening_date": opening,
            })
        return pd.DataFrame(rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])

    def _generate_sales(self, store_df, num_sales, now):
        keys = store_df["store_key"].tolist()
        openings = pd.to_datetime(store_df["opening_date"]).tolist()
        ns = len(keys)

        rows = []
        for j in range(num_sales):
            # first pass guarantees every store gets at least one sale
            idx = j if j < ns else int(self.rng.integers(ns))
            opening = pd.Timestamp(openings[idx])
            span = max(1, (now - opening).days)
            trans_date = opening + pd.Timedelta(days=int(self.rng.integers(0, span)))
            amount = round(float(self.rng.uniform(10.0, 5000.0)), 2)
            biz_id = self._pick(self.BIZ_IDS)

            # inject dirty records (never on the very first row)
            if j > 0 and self.rng.random() < self.BAD_SALES_PROB:
                kind = int(self.rng.integers(3))
                if kind == 0:
                    amount = np.nan                      # NULL amount
                elif kind == 1:
                    amount = float(-abs(amount))         # non-positive amount
                else:
                    trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 60)))

            row = {
                "trans_date": trans_date,
                "store_key": keys[idx],
                "amount": amount,
                "biz_id": biz_id,
            }
            rows.append(row)

            # duplicated records to be removed by deduplication
            if j > 0 and self.rng.random() < self.DUPLICATE_SALES_PROB:
                rows.append(dict(row))

        return pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])

    def _generate_warehouses(self):
        return pd.DataFrame({
            "biz_id": list(self.BIZ_IDS),
            "git_repo": [f"warehouse-git-{k + 1:02d}" for k in range(len(self.BIZ_IDS))],
        })
