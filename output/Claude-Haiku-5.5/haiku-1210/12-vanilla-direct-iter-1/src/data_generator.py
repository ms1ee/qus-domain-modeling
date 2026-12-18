"""Simulated multi-source data generator for high-value store analytics."""
from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Optional, Tuple

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Atelier",
    "Maison Orient",
    "Aurelia",
    "Crown & Co",
    "Velvet Line",
    "Northstar Jewel",
]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
    "HQ/Central/Wuhan",
]
PRIVATE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise Partner",
    "Online Affiliate",
]
VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005", "BG006"]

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
    """Generates simulated store, sales and warehouse tables as DataFrames."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng = np.random.default_rng(seed)

    def generate_all_data(
        self, num_stores: int, num_sales: int
    ) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        if num_stores <= 0:
            raise ValueError("num_stores must be positive")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        now = datetime.now()
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales, now)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Store dimension table
    # ------------------------------------------------------------------
    def _generate_stores(self, num_stores: int) -> pd.DataFrame:
        rng = self.rng
        n = num_stores
        store_key = np.arange(1, n + 1)
        store_id = np.array([f"S{k:05d}" for k in store_key], dtype=object)

        brand = rng.choice(BRANDS, size=n).astype(object)
        brand[rng.random(n) < 0.1] = None  # simulate missing brand names

        org = rng.choice(ORG_PATHS, size=n).astype(object)
        pdt = rng.choice(
            PRIVATE_DOMAIN_TYPES, size=n, p=[0.35, 0.35, 0.2, 0.1]
        ).astype(object)
        vtype = rng.choice(VALUE_TYPES, size=n, p=[0.5, 0.3, 0.2]).astype(object)

        # Guarantee that at least some stores satisfy the high-value filter.
        vtype[0] = "High Value"
        pdt[0] = "Headquarters Direct"
        if n > 1:
            vtype[1] = "High Value"
            pdt[1] = "Regional Focus"

        earliest = datetime(2018, 1, 1)
        latest = datetime(2023, 6, 30)
        span = (latest - earliest).days
        offsets = rng.integers(0, span + 1, size=n)
        opening = pd.to_datetime(
            [earliest + timedelta(days=int(d)) for d in offsets]
        )

        return pd.DataFrame(
            {
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org,
                "private_domain_type": pdt,
                "a_value_type": vtype,
                "opening_date": opening,
            },
            columns=STORE_COLUMNS,
        )

    # ------------------------------------------------------------------
    # Sales detail table
    # ------------------------------------------------------------------
    def _generate_sales(
        self, store_df: pd.DataFrame, num_sales: int, now: datetime
    ) -> pd.DataFrame:
        rng = self.rng
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        n = len(store_df)
        keys = store_df["store_key"].to_numpy()
        openings = pd.to_datetime(store_df["opening_date"]).dt.date.to_numpy()

        # Round-robin store assignment ensures every store gets sales.
        store_idx = np.arange(num_sales) % n
        rng.shuffle(store_idx)

        today = now.date()
        floor_date = (now - timedelta(days=730)).date()

        dates = []
        amounts = []
        biz = []
        for i in store_idx:
            open_date = openings[i]
            start = min(max(open_date, floor_date), today)
            span = max((today - start).days, 0)
            offset = int(rng.integers(0, span + 1))
            dates.append(datetime.combine(start + timedelta(days=offset), time()))
            amounts.append(float(round(rng.lognormal(mean=7.8, sigma=0.7), 2)))
            biz.append(BIZ_IDS[int(rng.integers(len(BIZ_IDS)))])

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(dates),
                "store_key": keys[store_idx],
                "amount": amounts,
                "biz_id": biz,
            },
            columns=SALES_COLUMNS,
        )

        # Inject dirty records so cleansing logic is exercised.
        m = len(sales)

        def pick(frac: float) -> np.ndarray:
            k = max(1, int(m * frac))
            return rng.choice(m, size=min(k, m), replace=False)

        null_idx = pick(0.03)
        sales.iloc[null_idx, sales.columns.get_loc("amount")] = np.nan

        neg_idx = pick(0.02)
        neg_vals = sales["amount"].iloc[neg_idx].fillna(0.0).to_numpy()
        sales.iloc[neg_idx, sales.columns.get_loc("amount")] = -np.abs(neg_vals) * 0.0 - 1.0

        early_idx = pick(0.02)
        early_days = rng.integers(1, 61, size=len(early_idx))
        early_dates = sales["trans_date"].iloc[early_idx].to_numpy() - pd.to_timedelta(
            early_days, unit="D"
        ).to_numpy()
        sales.iloc[early_idx, sales.columns.get_loc("trans_date")] = early_dates

        dup_idx = pick(0.03)
        sales = pd.concat([sales, sales.iloc[dup_idx]], ignore_index=True)

        sales = sales.iloc[rng.permutation(len(sales))].reset_index(drop=True)
        return sales[SALES_COLUMNS]

    # ------------------------------------------------------------------
    # Warehouse information table
    # ------------------------------------------------------------------
    def _generate_warehouses(self) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "biz_id": BIZ_IDS,
                "git_repo": [f"wh-{b.lower()}" for b in BIZ_IDS],
            },
            columns=WAREHOUSE_COLUMNS,
        )
