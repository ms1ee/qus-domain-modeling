"""Simulated multi-source data generator for high-value store analytics."""

from __future__ import annotations

from datetime import date, timedelta
from typing import List, Sequence, Tuple

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
RELEVANT_PRIVATE_DOMAIN_TYPES: List[str] = ["Enterprise WeChat", "Mini Program", "Official Account"]
OTHER_PRIVATE_DOMAIN_TYPES: List[str] = ["Community Group", "App Member"]
NON_HIGH_VALUE_TYPES: List[str] = ["Normal Value", "Low Value"]
BRAND_NAMES: List[str] = ["Luxe Atelier", "Aurora Jewels", "Velvet Timepiece", "Maison Lumiere", "Noble Leather"]
REGIONS: List[str] = ["East", "South", "North", "West"]
CITIES: List[str] = ["Shanghai", "Shenzhen", "Beijing", "Chengdu", "Hangzhou", "Xi'an"]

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

    ANOMALY_RATE = 0.08
    DUPLICATE_RATE = 0.03
    MISSING_BRAND_RATE = 0.10

    def __init__(self, seed: int = 42) -> None:
        self._rng = np.random.default_rng(seed)
        self._today = date.today()

    def generate_all_data(self, num_stores: int, num_sales: int) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Return (store_df, sales_df, warehouse_df).

        sales_df contains exactly num_sales rows; a small share of them are duplicated
        copies of other rows so that deduplication has work to do.
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses(min(5, num_stores))
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _pick(self, seq: Sequence):
        return seq[int(self._rng.integers(len(seq)))]

    def _generate_stores(self, num_stores: int) -> pd.DataFrame:
        rows = []
        for i in range(num_stores):
            brand = None if self._rng.random() < self.MISSING_BRAND_RATE else self._pick(BRAND_NAMES)
            org_path = (
                f"Region-{self._pick(REGIONS)}/City-{self._pick(CITIES)}/"
                f"Mall-{int(self._rng.integers(1, 21)):02d}"
            )
            if i == 0:
                domain = RELEVANT_PRIVATE_DOMAIN_TYPES[0]
            elif self._rng.random() < 0.7:
                domain = self._pick(RELEVANT_PRIVATE_DOMAIN_TYPES)
            else:
                domain = self._pick(OTHER_PRIVATE_DOMAIN_TYPES)
            if i % 2 == 0 or self._rng.random() < 0.2:
                a_value = HIGH_VALUE_TYPE
            else:
                a_value = self._pick(NON_HIGH_VALUE_TYPES)
            opening = self._today - timedelta(days=int(self._rng.integers(400, 900)))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain,
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_warehouses(self, count: int) -> pd.DataFrame:
        rows = [
            {"biz_id": f"BIZ{j + 1:03d}", "git_repo": f"warehouse-repo-{j + 1:02d}"}
            for j in range(count)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df: pd.DataFrame, warehouse_df: pd.DataFrame, num_sales: int) -> pd.DataFrame:
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        # Total rows must equal num_sales: some of them are duplicated copies.
        dup_n = int(round(num_sales * self.DUPLICATE_RATE))
        if num_sales > 1:
            dup_n = min(max(1, dup_n), num_sales - 1)
        else:
            dup_n = 0
        base_n = num_sales - dup_n

        n_stores = len(store_df)
        wh_ids = warehouse_df["biz_id"].tolist()
        rows = []
        for j in range(base_n):
            # The first transactions are clean and cover every store at least once.
            guaranteed = j < n_stores
            store_idx = j if guaranteed else int(self._rng.integers(n_stores))
            store = store_df.iloc[store_idx]
            opening = store["opening_date"]
            span = (self._today - opening).days
            trans = opening + timedelta(days=int(self._rng.integers(0, span + 1)))
            amount = round(float(self._rng.uniform(50, 5000)), 2)
            biz = self._pick(wh_ids)

            if not guaranteed and self._rng.random() < self.ANOMALY_RATE:
                kind = int(self._rng.integers(3))
                if kind == 0:
                    amount = np.nan
                elif kind == 1:
                    amount = -abs(amount)
                else:
                    trans = opening - timedelta(days=int(self._rng.integers(1, 31)))

            rows.append(
                {
                    "trans_date": trans,
                    "store_key": store["store_key"],
                    "store_id": store["store_id"],
                    "amount": amount,
                    "biz_id": biz,
                }
            )

        sales = pd.DataFrame(rows, columns=SALES_COLUMNS)
        if dup_n > 0:
            picks = self._rng.integers(0, base_n, size=dup_n)
            sales = pd.concat([sales, sales.iloc[picks]], ignore_index=True)
        perm = self._rng.permutation(len(sales))
        sales = sales.iloc[perm].reset_index(drop=True)
        return sales
