"""Simulated multi-source data generator for the retail high-value store analytics tool."""
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High"
A_VALUE_TYPES = ["High", "Medium", "Low"]
PRIVATE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise Partner",
    "Online Affiliate",
]
BRANDS = ["Luxe Atelier", "Maison Crest", "Aurora Jewels", "Velvet Oak", "Summit Timepieces"]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/West/Chengdu",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
]
WAREHOUSE_BIZ_IDS = ["BIZ-01", "BIZ-02", "BIZ-03", "BIZ-04"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0 or num_sales <= 0:
            raise ValueError("num_stores and num_sales must be positive integers")

        now = pd.Timestamp(datetime.now()).normalize()

        # ---- Store dimension table ----
        store_keys = np.arange(1, num_stores + 1)
        opening_dates = now - pd.to_timedelta(
            self.rng.integers(1200, 1801, size=num_stores), unit="D"
        )
        a_types = []
        for i in range(num_stores):
            if i % 2 == 0:
                a_types.append(HIGH_VALUE_TYPE)
            elif i % 4 == 1:
                a_types.append("Medium")
            else:
                a_types.append("Low")
        # High-value stores cycle through all valid private domain types
        # (Headquarters Direct, Regional Focus, ...), other stores are spread too.
        domains = [PRIVATE_DOMAIN_TYPES[(i // 2) % len(PRIVATE_DOMAIN_TYPES)] for i in range(num_stores)]
        brands = [
            None if i % 7 == 0 else BRANDS[i % len(BRANDS)] for i in range(num_stores)
        ]  # some empty brands to exercise missing-value handling
        store_df = pd.DataFrame(
            {
                "store_key": store_keys,
                "store_id": [f"S{k:05d}" for k in store_keys],
                "brand_name": brands,
                "org_path": [ORG_PATHS[i % len(ORG_PATHS)] for i in range(num_stores)],
                "private_domain_type": domains,
                "a_value_type": a_types,
                "opening_date": pd.to_datetime(opening_dates),
            }
        )

        # ---- Sales detail table (round-robin over stores so every store has sales) ----
        idx = np.arange(num_sales)
        sales_store_keys = store_keys[idx % num_stores]
        amounts = np.round(self.rng.uniform(100.0, 3000.0, size=num_sales), 2)
        offsets = self.rng.integers(1, 541, size=num_sales)
        trans_dates = pd.to_datetime(now - pd.to_timedelta(offsets, unit="D"))
        biz_ids = np.array(WAREHOUSE_BIZ_IDS)[idx % len(WAREHOUSE_BIZ_IDS)]

        sales_df = pd.DataFrame(
            {
                "trans_date": trans_dates,
                "store_key": sales_store_keys,
                "amount": amounts.astype(float),
                "biz_id": biz_ids,
            }
        )

        # Inject abnormal records for cleansing demonstrations
        open_map = dict(zip(store_keys, pd.to_datetime(opening_dates)))
        mask_nan = idx % 25 == 3
        sales_df.loc[mask_nan, "amount"] = np.nan

        mask_neg = idx % 25 == 7
        sales_df.loc[mask_neg, "amount"] = -sales_df.loc[mask_neg, "amount"].abs()

        mask_early = idx % 25 == 11
        if mask_early.any():
            early_dates = [
                open_map[k] - pd.Timedelta(days=10)
                for k in sales_df.loc[mask_early, "store_key"]
            ]
            sales_df.loc[mask_early, "trans_date"] = pd.to_datetime(early_dates)

        # Inject duplicate records (same biz_id + trans_date + store)
        duplicates = sales_df[idx % 30 == 5]
        sales_df = pd.concat([sales_df, duplicates], ignore_index=True)
        sales_df = sales_df.sample(frac=1, random_state=self.seed).reset_index(drop=True)

        # ---- Warehouse information table ----
        warehouse_df = pd.DataFrame(
            {
                "biz_id": WAREHOUSE_BIZ_IDS,
                "git_repo": [f"wh-repo-{i + 1:02d}" for i in range(len(WAREHOUSE_BIZ_IDS))],
            }
        )

        return store_df, sales_df, warehouse_df
