"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = ["Luxora", "Maison Aurel", "Velvet Crest", "Aurum Line", "Noble Trace"]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    REGIONS = ["East", "West", "North", "South"]
    SALES_SPAN_DAYS = 730

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        self.rng = np.random.default_rng(self.seed)

        store_df = self._generate_store_table(num_stores)
        num_biz = max(2, num_stores // 3)
        biz_ids = [f"BIZ{i + 1:03d}" for i in range(num_biz)]
        warehouse_df = self._generate_warehouse_table(biz_ids)
        sales_df = self._generate_sales_table(store_df, biz_ids, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ helpers
    def _sales_start(self):
        today = pd.Timestamp(datetime.now().date())
        return today - pd.Timedelta(days=self.SALES_SPAN_DAYS)

    def _generate_store_table(self, n):
        sales_start = self._sales_start()
        rows = []
        for i in range(n):
            brand = self.BRANDS[i % len(self.BRANDS)]
            brand_value = None if i % 7 == 6 else brand  # some missing brands
            region = self.REGIONS[i % len(self.REGIONS)]
            org_path = f"HQ/{region}/Region-{region}/Store-{i + 1:04d}"
            private_type = self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)]
            a_value_type = "High" if i % 3 != 2 else "Standard"
            opening = sales_start - pd.Timedelta(days=int(self.rng.integers(30, 900)))
            rows.append({
                "store_key": 1000 + i,
                "store_id": f"S{i + 1:05d}",
                "brand_name": brand_value,
                "org_path": org_path,
                "private_domain_type": private_type,
                "a_value_type": a_value_type,
                "opening_date": opening,
            })
        df = pd.DataFrame(rows)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouse_table(self, biz_ids):
        return pd.DataFrame({
            "biz_id": biz_ids,
            "git_repo": [f"retail-wh-{i + 1:03d}" for i in range(len(biz_ids))],
        })

    def _generate_sales_table(self, store_df, biz_ids, num_sales):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if num_sales == 0 or store_df.empty:
            return pd.DataFrame(columns=columns)

        n = num_sales
        sales_start = self._sales_start()
        store_keys = store_df["store_key"].to_numpy()
        openings = pd.to_datetime(store_df["opening_date"]).to_numpy()

        idx = self.rng.integers(0, len(store_df), size=n)
        offsets = self.rng.integers(0, self.SALES_SPAN_DAYS + 1, size=n)
        trans_dates = (sales_start + pd.to_timedelta(offsets, unit="D")).to_numpy()
        amounts = np.round(self.rng.uniform(50, 3000, size=n), 2)
        biz = self.rng.choice(np.array(biz_ids, dtype=object), size=n)

        df = pd.DataFrame({
            "trans_date": pd.to_datetime(trans_dates),
            "store_key": store_keys[idx],
            "amount": amounts,
            "biz_id": biz,
        })

        # Injected anomalies for cleansing logic
        opening_rows = openings[idx]

        early = self.rng.random(n) < 0.03
        if early.any():
            early_dates = opening_rows[early] - np.timedelta64(15, "D")
            df.loc[early, "trans_date"] = pd.to_datetime(early_dates)

        negative = self.rng.random(n) < 0.03
        if negative.any():
            df.loc[negative, "amount"] = -df.loc[negative, "amount"]

        null_amount = self.rng.random(n) < 0.03
        if null_amount.any():
            df.loc[null_amount, "amount"] = np.nan

        # Duplicated transaction records for deduplication logic
        dup_count = max(1, n // 20)
        dup_idx = self.rng.choice(n, size=dup_count, replace=True)
        df = pd.concat([df, df.iloc[dup_idx]], ignore_index=True)
        df = df.iloc[self.rng.permutation(len(df))].reset_index(drop=True)

        df["trans_date"] = pd.to_datetime(df["trans_date"])
        return df[columns]
