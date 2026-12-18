"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRAND_NAMES = [
        "Luxe Avenue",
        "Maison Orion",
        "Aurora Jewels",
        "Velvet Atelier",
        "Crown & Co",
        None,  # deliberately empty brand names exercise the missing-value handling
    ]
    ORG_PATHS = [
        "Group/East/Shanghai",
        "Group/West/Chengdu",
        "Group/North/Beijing",
        "Group/South/Shenzhen",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "WeChat Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "App Membership",
    ]

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        rng = self.rng
        now = pd.Timestamp.now().normalize()
        num_biz = max(1, num_stores // 3)
        store_keys = np.arange(1, num_stores + 1)

        # ---------- store dimension table ----------
        brand_idx = rng.integers(0, len(self.BRAND_NAMES), size=num_stores)
        org_idx = rng.integers(0, len(self.ORG_PATHS), size=num_stores)
        pd_idx = rng.integers(0, len(self.PRIVATE_DOMAIN_TYPES), size=num_stores)
        opening_offsets = rng.integers(400, 1500, size=num_stores)
        opening_dates = (now - pd.to_timedelta(opening_offsets, unit="D")).to_numpy()

        store_df = pd.DataFrame({
            "store_key": store_keys,
            "store_id": [f"S{k:04d}" for k in store_keys],
            "brand_name": [self.BRAND_NAMES[i] for i in brand_idx],
            "org_path": [self.ORG_PATHS[i] for i in org_idx],
            "private_domain_type": [self.PRIVATE_DOMAIN_TYPES[i] for i in pd_idx],
            "opening_date": pd.to_datetime(opening_dates),
            "a_value_type": ["High Value" if i % 2 == 0 else "Standard Value"
                             for i in range(num_stores)],
        })

        # Each store belongs to one business group
        store_biz = np.array([f"BIZ{(i % num_biz) + 1:03d}" for i in range(num_stores)])

        # ---------- sales detail table ----------
        store_idx = rng.integers(0, num_stores, size=num_sales)
        opening_series = pd.Series(opening_dates)
        span_days = (now - opening_series).dt.days.to_numpy()
        offsets = np.floor(rng.random(num_sales) * (span_days[store_idx] + 1)).astype(int)
        trans_dates = pd.to_datetime(opening_series.to_numpy()[store_idx]) + pd.to_timedelta(
            offsets, unit="D")
        amounts = rng.lognormal(mean=8.0, sigma=0.6, size=num_sales).round(2)

        sales_df = pd.DataFrame({
            "trans_date": pd.to_datetime(trans_dates),
            "store_key": store_keys[store_idx],
            "amount": amounts.astype(float),
            "biz_id": store_biz[store_idx],
        })

        # Inject dirty data so that the cleansing steps have something to do
        if num_sales > 0:
            k = int(round(num_sales * 0.03))
            perm = rng.permutation(num_sales)
            null_idx = perm[:k]
            neg_idx = perm[k:2 * k]
            pre_idx = perm[2 * k:3 * k]
            sales_df.loc[null_idx, "amount"] = np.nan
            sales_df.loc[neg_idx, "amount"] = -sales_df.loc[neg_idx, "amount"].abs()
            sales_df.loc[pre_idx, "trans_date"] = (
                sales_df.loc[pre_idx, "trans_date"] - pd.Timedelta(days=60))

            dup_count = int(round(num_sales * 0.02))
            if dup_count > 0:
                dup_idx = rng.choice(num_sales, size=dup_count, replace=True)
                sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx]], ignore_index=True)

        sales_df = sales_df.reset_index(drop=True)

        # ---------- warehouse information table ----------
        warehouse_df = pd.DataFrame({
            "biz_id": [f"BIZ{i:03d}" for i in range(1, num_biz + 1)],
            "git_repo": [f"repo-wh-{i:03d}" for i in range(1, num_biz + 1)],
        })

        return store_df, sales_df, warehouse_df
