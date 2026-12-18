"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRAND_NAMES = ["Luxe Atelier", "Aurora Jewels", "Crest Watches", "Velvet Home", "Noble Leather"]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    PRIVATE_DOMAIN_PROBS = [0.4, 0.35, 0.25]
    BUSINESS_GROUPS = ["BG01", "BG02", "BG03", "BG04", "BG05"]
    WAREHOUSE_CODES = ["wh-east-01", "wh-west-02", "wh-south-03", "wh-north-04", "wh-central-05"]
    HISTORY_DAYS = 730

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be positive")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_store_table(num_stores)
        sales_df = self._generate_sales_table(num_sales, store_df)
        warehouse_df = self._generate_warehouse_table()
        return store_df, sales_df, warehouse_df

    def _generate_store_table(self, n):
        rng = self.rng
        today = pd.Timestamp(datetime.now().date())

        store_keys = []
        store_ids = []
        brands = []
        org_paths = []
        private_types = []
        a_value_types = []
        openings = []

        for i in range(n):
            key = i + 1
            store_keys.append(key)
            store_ids.append(f"S{key:04d}")

            if rng.random() < 0.1:
                brand = None  # missing brand, filled during cleansing
            else:
                brand = self.BRAND_NAMES[int(rng.integers(len(self.BRAND_NAMES)))]

            ptype_idx = int(rng.choice(len(self.PRIVATE_DOMAIN_TYPES), p=self.PRIVATE_DOMAIN_PROBS))
            ptype = self.PRIVATE_DOMAIN_TYPES[ptype_idx]
            a_value = "High Value" if rng.random() < 0.7 else "Standard"

            # Guarantee at least a couple of eligible stores for a non-empty pipeline
            if i == 0:
                brand = "Luxe Atelier"
                ptype = "Headquarters Direct"
                a_value = "High Value"
            elif i == 1:
                brand = brand if brand is not None else "Aurora Jewels"
                ptype = "Regional Focus"
                a_value = "High Value"

            brands.append(brand)
            private_types.append(ptype)
            a_value_types.append(a_value)
            org_paths.append(
                f"Region-{int(rng.integers(1, 6))}/City-{int(rng.integers(1, 20))}/Store-{key:04d}"
            )
            openings.append(today - pd.Timedelta(days=int(rng.integers(900, 1500))))

        return pd.DataFrame(
            {
                "store_key": store_keys,
                "store_id": store_ids,
                "brand_name": pd.Series(brands, dtype=object),
                "org_path": org_paths,
                "private_domain_type": private_types,
                "a_value_type": a_value_types,
                "opening_date": pd.to_datetime(openings),
            }
        )

    def _generate_sales_table(self, num, stores):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if num == 0:
            return pd.DataFrame(columns=columns)

        rng = self.rng
        today = pd.Timestamp(datetime.now().date())
        start = today - pd.Timedelta(days=self.HISTORY_DAYS)

        store_idx = rng.integers(0, len(stores), size=num)
        store_keys = stores["store_key"].to_numpy()[store_idx]
        offsets = rng.integers(0, self.HISTORY_DAYS + 1, size=num)
        dates = start + pd.to_timedelta(offsets, unit="D")
        amounts = np.round(rng.uniform(50, 5000, size=num), 2)
        bg_idx = rng.integers(0, len(self.BUSINESS_GROUPS), size=num)
        biz_ids = np.array(self.BUSINESS_GROUPS, dtype=object)[bg_idx]

        df = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(dates),
                "store_key": store_keys,
                "amount": amounts.astype(float),
                "biz_id": biz_ids,
            }
        )

        # Inject dirty data: nulls, non-positive amounts, pre-opening dates, duplicates
        k = min(max(1, int(round(num * 0.03))), num)

        null_idx = rng.choice(num, size=k, replace=False)
        df.loc[null_idx, "amount"] = np.nan

        zero_idx = rng.choice(num, size=k, replace=False)
        df.loc[zero_idx, "amount"] = np.where(
            rng.random(k) < 0.5, 0.0, -rng.uniform(1, 100, size=k)
        )

        open_map = dict(zip(stores["store_key"].tolist(), stores["opening_date"]))
        early_idx = rng.choice(num, size=k, replace=False)
        for i in early_idx:
            key = int(df.at[i, "store_key"])
            opening = pd.Timestamp(open_map[key])
            df.at[i, "trans_date"] = opening - pd.Timedelta(days=int(rng.integers(1, 30)))

        dup_idx = rng.choice(num, size=k, replace=False)
        df = pd.concat([df, df.iloc[dup_idx]], ignore_index=True)

        df = df.iloc[rng.permutation(len(df))].reset_index(drop=True)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        return df

    def _generate_warehouse_table(self):
        return pd.DataFrame(
            {
                "biz_id": self.BUSINESS_GROUPS,
                "git_repo": self.WAREHOUSE_CODES,
            }
        )
