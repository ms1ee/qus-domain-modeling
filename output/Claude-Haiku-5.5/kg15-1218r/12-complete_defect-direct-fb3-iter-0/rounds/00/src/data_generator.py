"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd
from datetime import datetime


BRANDS = [
    "Lumi Beauty",
    "Aurora Jewel",
    "Velvet Watch",
    "Noble Leather",
    "Crest Fashion",
    "Orchid Cosmetics",
]

REGIONS = {
    "East China": ["Shanghai", "Hangzhou", "Nanjing"],
    "South China": ["Shenzhen", "Guangzhou"],
    "North China": ["Beijing", "Tianjin"],
    "West China": ["Chengdu", "Xi'an"],
}

DEPARTMENTS = ["Flagship Operations", "Member Management", "Retail Ops"]

PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Enterprise WeChat",
    "Brand App",
    "Membership Community",
]

A_VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
A_VALUE_PROBS = [0.6, 0.3, 0.1]

BUSINESS_GROUPS = ["BG01", "BG02", "BG03", "BG04"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be a non-negative integer")

        now = pd.Timestamp(datetime.now()).normalize()
        store_df = self._generate_stores(num_stores, now)
        warehouse_df = self._generate_warehouse()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, now)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Store dimension table
    # ------------------------------------------------------------------
    def _generate_stores(self, n, now):
        rng = self._rng
        store_keys = np.arange(1, n + 1)
        store_ids = [f"S{k:05d}" for k in store_keys]

        brand = np.array(rng.choice(BRANDS, size=n), dtype=object)
        brand[rng.random(n) < 0.05] = None  # some missing brand names

        region_names = list(REGIONS.keys())
        org_paths = []
        for _ in range(n):
            region = region_names[rng.integers(len(region_names))]
            cities = REGIONS[region]
            city = cities[rng.integers(len(cities))]
            dept = DEPARTMENTS[rng.integers(len(DEPARTMENTS))]
            org_paths.append(f"{region}/{city}/{dept}")

        pdt = [str(v) for v in rng.choice(PRIVATE_DOMAIN_TYPES, size=n)]

        a_value = np.array(
            rng.choice(A_VALUE_TYPES, size=n, p=A_VALUE_PROBS), dtype=object
        )
        a_value[0] = "High Value"  # guarantee at least one high-value store

        offsets = rng.integers(365, 365 * 5, size=n)
        opening = (now - pd.to_timedelta(offsets, unit="D")).to_numpy()

        return pd.DataFrame(
            {
                "store_key": store_keys,
                "store_id": store_ids,
                "brand_name": brand,
                "org_path": org_paths,
                "private_domain_type": pdt,
                "a_value_type": a_value,
                "opening_date": opening,
            }
        )

    # ------------------------------------------------------------------
    # Warehouse information table
    # ------------------------------------------------------------------
    def _generate_warehouse(self):
        return pd.DataFrame(
            {
                "biz_id": BUSINESS_GROUPS,
                "git_repo": [f"wh-{bg.lower()}-repo" for bg in BUSINESS_GROUPS],
            }
        )

    # ------------------------------------------------------------------
    # Sales detail table
    # ------------------------------------------------------------------
    def _generate_sales(self, store_df, warehouse_df, num_sales, now):
        rng = self._rng
        columns = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        n_stores = len(store_df)
        idx = np.arange(num_sales) % n_stores  # every store receives sales

        store_keys = store_df["store_key"].to_numpy()[idx]
        store_ids = store_df["store_id"].to_numpy()[idx]
        opening_np = store_df["opening_date"].to_numpy()[idx].astype("datetime64[ns]")

        now64 = now.to_datetime64()
        span = (now64 - opening_np).astype("timedelta64[D]").astype(np.int64)
        span = np.maximum(span, 1)
        offsets = np.floor(rng.random(num_sales) * span).astype(np.int64)
        trans_np = opening_np + offsets.astype("timedelta64[D]")

        amount = np.round(rng.uniform(50.0, 3000.0, size=num_sales), 2).astype(float)
        biz_ids = rng.choice(warehouse_df["biz_id"].to_numpy(), size=num_sales)

        # Injected dirty data for cleansing: NULL, negative, zero and early dates
        m_null = rng.random(num_sales) < 0.05
        amount[m_null] = np.nan
        m_neg = rng.random(num_sales) < 0.03
        amount[m_neg] = -amount[m_neg]
        m_zero = rng.random(num_sales) < 0.02
        amount[m_zero] = 0.0

        m_early = rng.random(num_sales) < 0.03
        early_days = rng.integers(1, 61, size=num_sales).astype(np.int64)
        early = opening_np - early_days.astype("timedelta64[D]")
        trans_np = np.where(m_early, early, trans_np)

        return pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans_np),
                "store_key": store_keys,
                "store_id": store_ids,
                "amount": amount,
                "biz_id": biz_ids,
            }
        )
