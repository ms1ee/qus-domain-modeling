"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRAND_NAMES = [
        "Aurora Jewels",
        "Maison Lux",
        "Velvet Atelier",
        "Crown Watch",
        "Solstice Beauty",
        "Ivory Couture",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
    VALUE_TYPE_PROBS = [0.4, 0.4, 0.2]
    BIZ_IDS = ["BIZ01", "BIZ02", "BIZ03", "BIZ04", "BIZ05"]
    WAREHOUSE_CODES = ["WH-EAST-01", "WH-EAST-02", "WH-NORTH-01", "WH-SOUTH-01", "WH-WEST-01"]

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)
        self.today = pd.Timestamp.today().normalize()

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n):
        rng = self.rng
        store_keys = [1000 + i for i in range(n)]
        store_ids = [f"S{i + 1:04d}" for i in range(n)]

        brands = rng.choice(self.BRAND_NAMES, size=n).astype(object)
        null_brand = rng.random(n) < 0.05
        brands[null_brand] = None

        org_paths = rng.choice(self.ORG_PATHS, size=n).astype(object)
        domain_types = rng.choice(self.PRIVATE_DOMAIN_TYPES, size=n).astype(object)
        value_types = rng.choice(self.VALUE_TYPES, size=n, p=self.VALUE_TYPE_PROBS).astype(object)

        # Guarantee at least one qualifying high-value store for the pipeline.
        domain_types[0] = "Headquarters Direct"
        value_types[0] = "High Value"

        opening_offsets = rng.integers(365, 365 * 6, size=n)
        opening_dates = self.today - pd.to_timedelta(opening_offsets, unit="D")

        return pd.DataFrame(
            {
                "store_key": store_keys,
                "store_id": store_ids,
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": domain_types,
                "a_value_type": value_types,
                "opening_date": pd.to_datetime(opening_dates),
            }
        )

    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": list(self.BIZ_IDS),
                "git_repo": list(self.WAREHOUSE_CODES),
            }
        )

    def _generate_sales(self, store_df, n):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if n == 0:
            return pd.DataFrame(columns=columns)

        rng = self.rng
        # Round-robin assignment guarantees every store receives transactions when n >= stores.
        store_idx = np.arange(n) % len(store_df)
        store_keys = store_df["store_key"].to_numpy()[store_idx]
        open_dates = pd.to_datetime(store_df["opening_date"]).reset_index(drop=True)
        open_per_row = open_dates.iloc[store_idx].reset_index(drop=True)

        span_days = (self.today - open_per_row).dt.days.to_numpy()
        offsets = np.floor(rng.random(n) * (span_days + 1)).astype(int)
        trans_dates = (open_per_row + pd.to_timedelta(offsets, unit="D")).dt.normalize()

        amounts = rng.uniform(50.0, 3000.0, size=n).round(2)
        null_mask = rng.random(n) < 0.03
        amounts[null_mask] = np.nan
        neg_mask = (rng.random(n) < 0.03) & ~null_mask
        amounts[neg_mask] = -amounts[neg_mask]

        biz_ids = rng.choice(self.BIZ_IDS, size=n).astype(object)

        sales = pd.DataFrame(
            {
                "trans_date": trans_dates.to_numpy(),
                "store_key": store_keys,
                "amount": amounts,
                "biz_id": biz_ids,
            }
        )
        sales = sales.iloc[rng.permutation(n)].reset_index(drop=True)

        # Inject duplicate records to exercise deduplication.
        dup_count = int(n * 0.05)
        if dup_count > 0:
            duplicates = sales.iloc[rng.integers(0, n, size=dup_count)]
            sales = pd.concat([sales, duplicates], ignore_index=True)

        return sales[columns]
