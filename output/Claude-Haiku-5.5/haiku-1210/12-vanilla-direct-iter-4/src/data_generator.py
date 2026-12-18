"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    BRANDS = [
        "Luxora",
        "Maison Vale",
        "Aurelia",
        "Noble Thread",
        "Crest & Co",
        "Velvet Oak",
        "Sterling House",
        "Lumiere",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
        "HQ/Central/Wuhan",
    ]
    DOMAIN_TYPES = [
        "Headquarters Direct",
        "Regional Focus",
        "Franchise Partner",
        "Online Only",
    ]
    VALUE_TYPES = ["High Value", "Standard Value", "Low Value"]
    VALUE_TYPE_WEIGHTS = [0.5, 0.3, 0.2]

    BRAND_NULL_RATE = 0.10
    OUTLIER_RATE = 0.03
    NULL_RATE = 0.03
    DUPLICATE_RATE = 0.05

    OPENING_START = datetime(2019, 1, 1)
    OPENING_SPAN_DAYS = 365 * 5
    SALES_WINDOW_DAYS = 730

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 1:
            raise ValueError("num_sales must be at least 1")

        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouse(int(num_stores))
        sales_df = self._generate_sales(store_df, warehouse_df, int(num_sales))
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _pick(self, options):
        return options[int(self._rng.integers(len(options)))]

    def _generate_stores(self, num_stores):
        rows = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one qualifying high-value store.
                value_type = "High Value"
                domain = "Headquarters Direct"
            else:
                value_type = str(
                    self._rng.choice(self.VALUE_TYPES, p=self.VALUE_TYPE_WEIGHTS)
                )
                domain = self._pick(self.DOMAIN_TYPES)

            brand = None if self._rng.random() < self.BRAND_NULL_RATE else self._pick(self.BRANDS)
            opening = self.OPENING_START + timedelta(
                days=int(self._rng.integers(0, self.OPENING_SPAN_DAYS))
            )
            rows.append(
                {
                    "store_key": 1000 + i + 1,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self._pick(self.ORG_PATHS),
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(rows)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _biz_ids(self, num_stores):
        count = max(2, min(8, num_stores // 2 + 1))
        return [f"BG{idx:02d}" for idx in range(1, count + 1)]

    def _generate_warehouse(self, num_stores):
        biz_ids = self._biz_ids(num_stores)
        warehouse_df = pd.DataFrame(
            {
                "biz_id": biz_ids,
                "git_repo": [f"wh-{biz.lower()}-repo" for biz in biz_ids],
            }
        )
        return warehouse_df

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        now = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        window_start = now - timedelta(days=self.SALES_WINDOW_DAYS)
        biz_ids = list(warehouse_df["biz_id"])
        store_keys = store_df["store_key"].tolist()
        openings = [pd.Timestamp(d).to_pydatetime() for d in store_df["opening_date"]]
        num_stores = len(store_keys)

        records = []
        for i in range(num_sales):
            s_idx = i if i < num_stores else int(self._rng.integers(num_stores))
            opening = openings[s_idx]

            start = max(opening, window_start)
            if start >= now:
                start = now - timedelta(days=1)
            span = max((now - start).days, 0)
            trans = start + timedelta(days=int(self._rng.integers(0, span + 1)))

            outlier_date = self._rng.random() < self.OUTLIER_RATE
            outlier_amount = self._rng.random() < self.OUTLIER_RATE
            null_amount = self._rng.random() < self.NULL_RATE

            if outlier_date:
                trans = opening - timedelta(days=int(self._rng.integers(1, 60)))

            amount = round(float(self._rng.uniform(50.0, 3000.0)), 2)
            if null_amount:
                amount = np.nan
            elif outlier_amount:
                amount = -amount if self._rng.random() < 0.5 else 0.0

            records.append(
                {
                    "trans_date": trans,
                    "store_key": store_keys[s_idx],
                    "amount": amount,
                    "biz_id": self._pick(biz_ids),
                }
            )

        # Inject duplicate transactions to exercise deduplication.
        num_dup = int(round(num_sales * self.DUPLICATE_RATE))
        if records and num_dup > 0:
            for _ in range(num_dup):
                records.append(dict(records[int(self._rng.integers(len(records)))]))

        sales_df = pd.DataFrame(records, columns=["trans_date", "store_key", "amount", "biz_id"])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = sales_df["amount"].astype(float)
        sales_df = sales_df.iloc[self._rng.permutation(len(sales_df))].reset_index(drop=True)
        return sales_df
