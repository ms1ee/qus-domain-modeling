"""
Simulated multi-source data generator for high-value retail brand store analytics.
"""

import numpy as np
import pandas as pd
from datetime import datetime

try:
    from src.data_processor import HIGH_VALUE_LABEL, RELEVANT_PRIVATE_DOMAIN_TYPES
except ImportError:
    from data_processor import HIGH_VALUE_LABEL, RELEVANT_PRIVATE_DOMAIN_TYPES

NON_RELEVANT_DOMAIN_TYPE = "Public Domain"
NORMAL_VALUE_LABEL = "Normal Value"
BRAND_NAMES = [
    "Luxora",
    "Aurelia",
    "Maison Vela",
    "Nordic Pearl",
    "Velvet Oak",
    "Crystal Lane",
]
ORG_REGIONS = ["East China", "South China", "North China", "West China"]
ORG_CITIES = ["City A", "City B", "City C", "City D", "City E"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    LOOKBACK_DAYS = 365

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        if num_stores <= 0:
            raise ValueError("num_stores must be positive")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())
        warehouse_df = self._generate_warehouses(max(2, min(10, num_stores)))
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df, today)
        return store_df, sales_df, warehouse_df

    def _generate_warehouses(self, count):
        return pd.DataFrame({
            "biz_id": [f"BIZ{i:03d}" for i in range(1, count + 1)],
            "git_repo": [f"wh-repo-{i:03d}" for i in range(1, count + 1)],
        })

    def _generate_stores(self, num_stores, today):
        rng = self._rng
        high = rng.random(num_stores) < 0.6
        high[0] = True  # guarantee at least one high-value store

        domains = []
        for i in range(num_stores):
            if high[i] and (i == 0 or rng.random() < 0.85):
                domains.append(str(RELEVANT_PRIVATE_DOMAIN_TYPES[
                    int(rng.integers(len(RELEVANT_PRIVATE_DOMAIN_TYPES)))]))
            elif high[i]:
                domains.append(NON_RELEVANT_DOMAIN_TYPE)
            else:
                options = RELEVANT_PRIVATE_DOMAIN_TYPES + [NON_RELEVANT_DOMAIN_TYPE]
                domains.append(str(options[int(rng.integers(len(options)))]))

        brands = []
        for _ in range(num_stores):
            if rng.random() < 0.05:
                brands.append(None)  # missing brand, later filled as 'Unknown Brand'
            else:
                brands.append(BRAND_NAMES[int(rng.integers(len(BRAND_NAMES)))])

        org_paths = []
        for _ in range(num_stores):
            region = ORG_REGIONS[int(rng.integers(len(ORG_REGIONS)))]
            city = ORG_CITIES[int(rng.integers(len(ORG_CITIES)))]
            org_paths.append(f"{region}/{city}/Retail Operations")

        opening_days = rng.integers(400, 1500, num_stores)
        opening_dates = pd.to_datetime([today - pd.Timedelta(days=int(d)) for d in opening_days])

        return pd.DataFrame({
            "store_key": [f"SK{i:05d}" for i in range(1, num_stores + 1)],
            "store_id": [f"S{i:05d}" for i in range(1, num_stores + 1)],
            "brand_name": brands,
            "org_path": org_paths,
            "private_domain_type": domains,
            "a_value_type": np.where(high, HIGH_VALUE_LABEL, NORMAL_VALUE_LABEL),
            "opening_date": opening_dates,
        })

    def _generate_sales(self, num_sales, store_df, warehouse_df, today):
        rng = self._rng
        if num_sales == 0:
            return pd.DataFrame(columns=["trans_date", "store_key", "amount", "biz_id"])

        store_idx = np.arange(num_sales) % len(store_df)  # round-robin across stores
        days_ago = rng.integers(0, self.LOOKBACK_DAYS, num_sales)
        trans_ns = (today - pd.to_timedelta(days_ago, unit="D")).values.astype("datetime64[ns]")

        opening_ns = pd.to_datetime(store_df["opening_date"]).values.astype("datetime64[ns]")[store_idx]
        store_keys = store_df["store_key"].to_numpy()[store_idx]

        amounts = np.round(rng.uniform(200, 3000, num_sales), 2).astype(float)
        biz_ids = warehouse_df["biz_id"].to_numpy()[rng.integers(0, len(warehouse_df), num_sales)]

        # Inject a small share of abnormal records for cleansing.
        roll = rng.random(num_sales)
        null_mask = roll < 0.02
        zero_mask = (roll >= 0.02) & (roll < 0.04)
        early_mask = (roll >= 0.04) & (roll < 0.05)
        amounts[null_mask] = np.nan
        amounts[zero_mask] = 0.0
        trans_ns[early_mask] = opening_ns[early_mask] - np.timedelta64(30, "D")

        return pd.DataFrame({
            "trans_date": pd.to_datetime(trans_ns),
            "store_key": store_keys,
            "amount": amounts,
            "biz_id": biz_ids,
        })
