"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd

PRIVATE_DOMAIN_TYPES = ["Membership", "Mini Program", "Enterprise WeChat", "Other"]
A_VALUE_TYPES = ["High Value", "Normal Value"]
BRANDS = ["Luxe Bags", "Aurora Jewelry", "Velvet Watch", "Noble Cosmetics", "Crest Fashion"]
REGIONS = ["North", "South", "East", "West"]
WAREHOUSE_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]

OPENING_START = "2018-01-01"
OPENING_SPAN_DAYS = 1826  # openings fall within 2018-2022
TRANS_START = "2023-01-01"
TRANS_SPAN_DAYS = 731  # transactions fall within 2023-2024


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self):
        self.seed = 42

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        rng = np.random.default_rng(self.seed)

        # ---- store dimension table ----
        store_keys = np.arange(1, num_stores + 1)
        store_ids = np.array([f"ST{k:05d}" for k in store_keys], dtype=object)
        brands = rng.choice(BRANDS, size=num_stores).astype(object)
        missing_brand = rng.random(num_stores) < 0.1
        brands[missing_brand] = None
        regions = rng.choice(REGIONS, size=num_stores)
        cities = rng.integers(1, 8, size=num_stores)
        org_paths = [
            f"{region}/City{city:02d}/{sid}"
            for region, city, sid in zip(regions, cities, store_ids)
        ]
        private_types = [PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)] for i in range(num_stores)]
        a_value_types = ["High Value" if i % 2 == 0 else "Normal Value" for i in range(num_stores)]
        opening_dates = pd.to_datetime(
            rng.integers(0, OPENING_SPAN_DAYS, size=num_stores),
            unit="D",
            origin=pd.Timestamp(OPENING_START),
        )

        store_df = pd.DataFrame({
            "store_key": store_keys,
            "store_id": store_ids,
            "brand_name": brands,
            "org_path": org_paths,
            "private_domain_type": private_types,
            "a_value_type": a_value_types,
            "opening_date": opening_dates,
        })

        # ---- warehouse information table ----
        warehouse_df = pd.DataFrame({
            "biz_id": WAREHOUSE_IDS,
            "git_repo": [f"wh-repo-{i:02d}" for i in range(1, len(WAREHOUSE_IDS) + 1)],
        })

        # ---- sales detail table ----
        m = num_sales
        sales_store_keys = (np.arange(m) % num_stores) + 1
        sales_biz_ids = rng.choice(WAREHOUSE_IDS, size=m)
        trans_dates = pd.to_datetime(
            rng.integers(0, TRANS_SPAN_DAYS, size=m),
            unit="D",
            origin=pd.Timestamp(TRANS_START),
        )
        amounts = np.round(rng.lognormal(mean=6.0, sigma=0.6, size=m), 2).astype(float)

        # inject NULL amounts
        n_null = max(1, int(0.03 * m))
        null_idx = rng.choice(m, size=min(n_null, m), replace=False)
        amounts[null_idx] = np.nan

        # inject abnormal (<=0) amounts
        remaining = np.setdiff1d(np.arange(m), null_idx)
        n_bad = max(1, int(0.03 * m))
        bad_idx = rng.choice(remaining, size=min(n_bad, len(remaining)), replace=False)
        amounts[bad_idx] = -np.abs(amounts[bad_idx])

        sales_df = pd.DataFrame({
            "store_key": sales_store_keys,
            "biz_id": sales_biz_ids,
            "trans_date": trans_dates,
            "amount": amounts,
        })

        # inject duplicate records to exercise deduplication
        dup_n = max(1, int(0.05 * m))
        duplicates = sales_df.sample(n=dup_n, replace=True, random_state=self.seed)
        sales_df = pd.concat([sales_df, duplicates], ignore_index=True)

        return store_df, sales_df, warehouse_df
