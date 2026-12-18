"""Simulated multi-source data generation for high-value retail store analytics."""

from __future__ import annotations

from datetime import date
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
RELEVANT_PRIVATE_DOMAIN_TYPES: List[str] = [
    "Enterprise WeChat",
    "Membership Mini Program",
    "Brand App",
]
OTHER_PRIVATE_DOMAIN_TYPES: List[str] = [
    "Douyin Store",
    "Official Account",
]
BRAND_NAMES: List[Optional[str]] = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Velvet Timepiece",
    "Noble Leather",
    "Crystal Cosmetics",
    "Pearl Boutique",
    "Imperial Watch",
    None,
    "",
]
REGIONS = ["East", "South", "North", "West"]
CITIES = ["Shanghai", "Shenzhen", "Beijing"]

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
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    WAREHOUSE_COUNT = 5

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = np.random.default_rng(seed)

    def generate_all_data(
        self, num_stores: int, num_sales: int
    ) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        warehouse_df = self._generate_warehouses()
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ helpers
    def _pick(self, seq):
        return seq[int(self._rng.integers(0, len(seq)))]

    def _generate_warehouses(self) -> pd.DataFrame:
        rows = [
            {"biz_id": f"BIZ{i + 1:03d}", "git_repo": f"retail-wh-{i + 1:02d}"}
            for i in range(self.WAREHOUSE_COUNT)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_stores(self, num_stores: int) -> pd.DataFrame:
        rows = []
        for i in range(num_stores):
            # Deterministic backbone guarantees high-value relevant stores exist.
            is_high = (i % 2 == 0)
            is_relevant = (i % 4 != 3)
            if is_relevant:
                private_type = RELEVANT_PRIVATE_DOMAIN_TYPES[i % len(RELEVANT_PRIVATE_DOMAIN_TYPES)]
            else:
                private_type = OTHER_PRIVATE_DOMAIN_TYPES[i % len(OTHER_PRIVATE_DOMAIN_TYPES)]
            a_value = HIGH_VALUE_TYPE if is_high else self._pick(["Standard Value", "Normal Value"])
            org_path = (
                f"Region {REGIONS[i % len(REGIONS)]} / City {CITIES[i % len(CITIES)]} "
                f"/ Mall {i + 1:03d}"
            )
            opening = pd.Timestamp("2020-01-01") + pd.Timedelta(days=int(self._rng.integers(0, 900)))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"ST{i + 1:04d}",
                    "brand_name": self._pick(BRAND_NAMES),
                    "org_path": org_path,
                    "private_domain_type": private_type,
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_sales(
        self, store_df: pd.DataFrame, warehouse_df: pd.DataFrame, num_sales: int
    ) -> pd.DataFrame:
        if num_sales == 0 or store_df.empty or warehouse_df.empty:
            return pd.DataFrame(columns=SALES_COLUMNS)

        window_start = pd.Timestamp("2022-01-01")
        window_end = pd.Timestamp(date.today()) - pd.Timedelta(days=7)
        if window_end <= window_start:
            window_end = window_start + pd.Timedelta(days=365)

        store_keys = store_df["store_key"].tolist()
        openings = [pd.Timestamp(v) for v in store_df["opening_date"].tolist()]
        biz_ids = warehouse_df["biz_id"].tolist()

        records = []
        for _ in range(num_sales):
            idx = int(self._rng.integers(0, len(store_keys)))
            open_ts = openings[idx]
            lo = max(open_ts, window_start)
            if lo >= window_end:
                lo = window_end - pd.Timedelta(days=30)
            span = max((window_end - lo).days, 0)
            trans = lo + pd.Timedelta(days=int(self._rng.integers(0, span + 1)))
            amount = round(float(self._rng.uniform(300.0, 12000.0)), 2)

            # Inject dirty records for the cleansing stage.
            roll = self._rng.random()
            if roll < 0.03:
                amount = np.nan  # NULL amount
            elif roll < 0.05:
                amount = -amount  # non-positive amount
            elif roll < 0.07:
                trans = open_ts - pd.Timedelta(days=int(self._rng.integers(1, 30)))  # before opening

            records.append(
                {
                    "trans_date": trans,
                    "store_key": store_keys[idx],
                    "amount": amount,
                    "biz_id": biz_ids[int(self._rng.integers(0, len(biz_ids)))],
                }
            )

        # Inject duplicate records for the deduplication stage.
        dup_count = max(1, int(round(num_sales * 0.03)))
        for _ in range(dup_count):
            source = records[int(self._rng.integers(0, len(records)))]
            records.append(dict(source))

        df = pd.DataFrame(records, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = df["amount"].astype(float)
        return df
