"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = ["Luxora", "Aurelia", "Maison Vero", "Crestline", "Velvet Oak", "Noble Hue"]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]
PRIVATE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise Partner",
    "Online Affiliate",
]
A_VALUE_TYPES = ["High Value", "Normal", "Low Value"]
BIZ_WAREHOUSE = [
    ("BG01", "wh-east-01"),
    ("BG02", "wh-west-02"),
    ("BG03", "wh-north-03"),
    ("BG04", "wh-south-04"),
    ("BG05", "wh-central-05"),
]
BIZ_IDS = [b for b, _ in BIZ_WAREHOUSE]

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
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n):
        if n <= 0:
            return pd.DataFrame(columns=STORE_COLUMNS)
        rng = self.rng
        now = pd.Timestamp(datetime.now()).normalize()

        brand = [BRANDS[i] for i in rng.integers(0, len(BRANDS), n)]
        null_brand = rng.random(n) < 0.08
        brand = [None if null_brand[i] else brand[i] for i in range(n)]
        org = [ORG_PATHS[i] for i in rng.integers(0, len(ORG_PATHS), n)]
        pdt = [PRIVATE_DOMAIN_TYPES[i] for i in rng.integers(0, len(PRIVATE_DOMAIN_TYPES), n)]
        avt = [A_VALUE_TYPES[i] for i in rng.choice(len(A_VALUE_TYPES), n, p=[0.5, 0.3, 0.2])]

        # Guarantee at least a couple of qualifying high-value stores.
        if n >= 1:
            pdt[0], avt[0] = "Headquarters Direct", "High Value"
        if n >= 2:
            pdt[1], avt[1] = "Regional Focus", "High Value"

        opening = now - pd.to_timedelta(rng.integers(400, 1000, n), unit="D")

        return pd.DataFrame(
            {
                "store_key": 1000 + np.arange(n),
                "store_id": [f"S{i + 1:04d}" for i in range(n)],
                "brand_name": brand,
                "org_path": org,
                "private_domain_type": pdt,
                "a_value_type": avt,
                "opening_date": pd.DatetimeIndex(opening),
            },
            columns=STORE_COLUMNS,
        )

    def _generate_sales(self, store_df, num_sales):
        if store_df.empty or num_sales <= 0:
            return pd.DataFrame(columns=SALES_COLUMNS)
        rng = self.rng
        now = pd.Timestamp(datetime.now()).normalize()
        n_st = len(store_df)

        if num_sales >= n_st:
            idx = np.concatenate([np.arange(n_st), rng.integers(0, n_st, num_sales - n_st)])
            rng.shuffle(idx)
        else:
            idx = rng.choice(n_st, num_sales, replace=False)
        m = len(idx)

        openings = pd.Series(store_df["opening_date"].to_numpy()[idx])
        span = (now - openings).dt.days.clip(lower=1).to_numpy()
        offsets = np.floor(rng.random(m) * span).astype(int)
        trans = pd.Series(openings.values + pd.to_timedelta(offsets, unit="D").values)

        amount = np.round(rng.lognormal(mean=6.3, sigma=0.5, size=m), 2).astype(float)
        biz = [BIZ_IDS[i] for i in rng.integers(0, len(BIZ_IDS), m)]
        store_key = store_df["store_key"].to_numpy()[idx]

        # Injected dirty data for the cleansing stage.
        mask_neg = rng.random(m) < 0.03
        if mask_neg.any():
            amount[mask_neg] = rng.choice([0.0, -10.0, -55.5], size=int(mask_neg.sum()))
        mask_null = rng.random(m) < 0.03
        amount[mask_null] = np.nan
        mask_early = rng.random(m) < 0.03
        early_days = rng.integers(1, 60, m) * mask_early
        trans = trans - pd.to_timedelta(early_days, unit="D").values

        df = pd.DataFrame(
            {
                "trans_date": trans.values,
                "store_key": store_key,
                "amount": amount,
                "biz_id": biz,
            },
            columns=SALES_COLUMNS,
        )

        # Exact duplicates for the deduplication stage.
        dup_n = max(1, int(m * 0.03))
        dup_rows = df.iloc[rng.integers(0, m, dup_n)]
        df = pd.concat([df, dup_rows], ignore_index=True)
        return df

    def _generate_warehouses(self):
        return pd.DataFrame(BIZ_WAREHOUSE, columns=WAREHOUSE_COLUMNS)
