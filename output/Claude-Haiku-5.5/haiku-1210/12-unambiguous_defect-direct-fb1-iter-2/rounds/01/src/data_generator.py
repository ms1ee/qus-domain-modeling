"""Simulated multi-source data generator for high-value retail store analytics."""

import math
from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    HIGH_VALUE = "High Value"
    BRANDS = [
        "Luxora",
        "Maison Aurelle",
        "Velvet Crown",
        "Noble Thread",
        "Aster & Co",
        "Gilded Oak",
    ]
    REGIONS = ["North", "South", "East", "West", "Central"]
    PRIVATE_DOMAIN_TYPES = [
        "Membership Program",
        "Community Group",
        "Mini Program",
        "Live Streaming",
        "Email Subscription",
    ]
    RELEVANT_PRIVATE_DOMAIN_TYPES = ["Membership Program", "Community Group", "Mini Program"]
    NON_HIGH_VALUE_TYPES = ["Standard Value", "Low Value"]

    HIGH_VALUE_SHARE = 0.6
    HIGH_VALUE_SALES_SHARE = 0.8

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses(num_stores)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _pick(self, options):
        return options[int(self.rng.integers(len(options)))]

    def _generate_stores(self, num_stores):
        today = pd.Timestamp(datetime.now().date())
        high_count = max(1, math.ceil(num_stores * self.HIGH_VALUE_SHARE))

        is_high = np.zeros(num_stores, dtype=bool)
        is_high[self.rng.permutation(num_stores)[:high_count]] = True

        records = []
        for i in range(num_stores):
            key = i + 1
            high = bool(is_high[i])
            brand = self._pick(self.BRANDS)
            if self.rng.random() < 0.1:
                brand = None  # simulate missing brand names
            private_type = (
                self._pick(self.RELEVANT_PRIVATE_DOMAIN_TYPES)
                if high
                else self._pick(self.PRIVATE_DOMAIN_TYPES)
            )
            a_value = self.HIGH_VALUE if high else self._pick(self.NON_HIGH_VALUE_TYPES)
            org_path = (
                f"{self._pick(self.REGIONS)}/City{int(self.rng.integers(1, 20)):02d}"
                f"/District{int(self.rng.integers(1, 10)):02d}"
            )
            opening = today - pd.Timedelta(days=int(self.rng.integers(365, 1095)))
            records.append(
                {
                    "store_key": key,
                    "store_id": f"S{key:05d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_type,
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(
            records,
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

    def _generate_warehouses(self, num_stores):
        num_biz = max(2, num_stores // 2)
        records = []
        for i in range(1, num_biz + 1):
            records.append(
                {
                    "biz_id": f"BG{i:03d}",
                    "git_repo": f"WH-{i:03d}",
                    "warehouse_location": self._pick(self.REGIONS),
                }
            )
        return pd.DataFrame(records, columns=["biz_id", "git_repo", "warehouse_location"])

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        today = pd.Timestamp(datetime.now().date())
        high_keys = store_df.loc[
            store_df["a_value_type"] == self.HIGH_VALUE, "store_key"
        ].tolist()
        all_keys = store_df["store_key"].tolist()
        open_map = dict(zip(store_df["store_key"], store_df["opening_date"]))
        biz_ids = warehouse_df["biz_id"].tolist()

        rows = []
        for _ in range(num_sales):
            if high_keys and self.rng.random() < self.HIGH_VALUE_SALES_SHARE:
                key = self._pick(high_keys)
            else:
                key = self._pick(all_keys)

            opening = pd.Timestamp(open_map[key])
            span = max(1, (today - opening).days)
            trans_date = opening + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            amount = round(float(self.rng.lognormal(mean=6.0, sigma=0.6)), 2)
            biz_id = self._pick(biz_ids)

            roll = self.rng.random()
            if roll < 0.03:
                amount = np.nan  # NULL amount
            elif roll < 0.06:
                amount = -abs(amount)  # non-positive amount
            elif roll < 0.09:
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 30)))

            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": int(key),
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

            if self.rng.random() < 0.05:
                rows.append(dict(rows[-1]))  # duplicate record

        return pd.DataFrame(rows, columns=columns)
