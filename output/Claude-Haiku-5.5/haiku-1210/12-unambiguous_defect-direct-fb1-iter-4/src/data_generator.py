"""Simulated multi-source data generator for high-value retail brand store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = ["Luxora", "Aurelia", "Maison Vel", "Prestige Co", "Gilded Lane"]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]
# The first four types are relevant private domain types; the last one is not.
PRIVATE_DOMAIN_TYPES = [
    "Brand Mall",
    "Community Group",
    "Mini Program",
    "Membership",
    "Third-Party Platform",
]
A_VALUE_HIGH = "High Value"
A_VALUE_STANDARD = "Standard Value"


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)
        self._now = datetime.now()

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        self._now = datetime.now()
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses(max(3, num_stores // 3))
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _generate_stores(self, n):
        rng = self._rng
        idx = np.arange(n)
        store_keys = idx + 1
        store_ids = [f"S{k:05d}" for k in store_keys]

        brand_choice = rng.integers(0, len(BRAND_NAMES), size=n)
        brands = [BRAND_NAMES[i] for i in brand_choice]
        null_mask = rng.random(n) < 0.15
        brands = [None if is_null else b for b, is_null in zip(brands, null_mask)]

        org_choice = rng.integers(0, len(ORG_PATHS), size=n)
        org_paths = [ORG_PATHS[i] for i in org_choice]

        # Deterministic cycling guarantees a mix of high-value and relevant types.
        private_types = [PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)] for i in idx]
        a_values = [A_VALUE_HIGH if i % 2 == 0 else A_VALUE_STANDARD for i in idx]

        opening_offsets = rng.integers(400, 1001, size=n)
        base = pd.Timestamp(self._now.date())
        opening_dates = base - pd.to_timedelta(opening_offsets, unit="D")

        return pd.DataFrame(
            {
                "store_key": store_keys,
                "store_id": store_ids,
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": private_types,
                "a_value_type": a_values,
                "opening_date": pd.DatetimeIndex(opening_dates),
            }
        )

    def _generate_warehouses(self, n):
        codes = [f"BG{i:03d}" for i in range(1, n + 1)]
        repos = [f"warehouse-repo-{code.lower()}" for code in codes]
        return pd.DataFrame({"biz_id": codes, "git_repo": repos})

    def _generate_sales(self, store_df, warehouse_df, n):
        rng = self._rng
        num_st = len(store_df)

        # Guarantee every store receives at least one transaction when possible.
        base_idx = np.arange(min(n, num_st))
        extra_idx = rng.integers(0, num_st, size=n - len(base_idx))
        st_idx = np.concatenate([base_idx, extra_idx])

        open_dates = pd.DatetimeIndex(
            pd.to_datetime(store_df["opening_date"]).dt.normalize().to_numpy()[st_idx]
        )
        now_norm = pd.Timestamp(self._now.date())
        span = np.asarray((now_norm - open_dates).days, dtype=float)
        offsets = np.floor(rng.random(n) * span).astype(int)
        trans = open_dates + pd.to_timedelta(offsets, unit="D")

        # Simulated early transactions (before store opening) to be filtered out.
        early_mask = rng.random(n) < 0.02
        early_days = rng.integers(1, 60, size=n)
        trans = trans - pd.to_timedelta(np.where(early_mask, early_days, 0), unit="D")

        amount = rng.uniform(50, 5000, size=n).round(2)
        amount = np.where(rng.random(n) < 0.02, 0.0, amount)              # zero amounts
        amount = np.where(rng.random(n) < 0.02, -np.abs(amount), amount)  # negative amounts
        amount = np.where(rng.random(n) < 0.04, np.nan, amount)           # NULL amounts

        biz_ids = rng.choice(warehouse_df["biz_id"].to_numpy(), size=n)
        store_keys = store_df["store_key"].to_numpy()[st_idx]

        sales_df = pd.DataFrame(
            {
                "trans_date": pd.DatetimeIndex(trans),
                "store_key": store_keys,
                "amount": amount,
                "biz_id": biz_ids,
            }
        )

        # Inject some exact duplicate records (by overwriting existing rows so the
        # total number of sales records stays exactly num_sales).
        if n > 1:
            dup_count = max(1, int(n * 0.03))
            src = rng.integers(0, n, size=dup_count)
            dst = rng.choice(n, size=dup_count, replace=False)
            copied = sales_df.iloc[src].copy()
            copied.index = dst
            sales_df.loc[dst, :] = copied

        sales_df = sales_df.sample(frac=1, random_state=int(rng.integers(1, 10**9)))
        return sales_df.reset_index(drop=True)
