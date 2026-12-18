"""Simulated multi-source data generation for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = ["Luxe Mode", "Aurum Jewelry", "Velvet Watch", "Crown Cosmetics", "Noble Leather"]
PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat"]
HIGH_VALUE = "High Value"
NON_HIGH_VALUE_TYPES = ["Standard Value", "Low Value"]
NUM_WAREHOUSES = 5
NOISE_RATE = 0.03
HIGH_VALUE_SALES_SHARE = 0.85
SALES_COLUMNS = ["trans_date", "store_key", "biz_id", "amount"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())
        warehouse_df = self._generate_warehouses()
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df, today)
        return store_df, sales_df, warehouse_df

    def _generate_warehouses(self):
        biz_ids = [f"BIZ{i:03d}" for i in range(1, NUM_WAREHOUSES + 1)]
        git_repos = [f"WH-{i:03d}" for i in range(1, NUM_WAREHOUSES + 1)]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": git_repos})

    def _generate_stores(self, num_stores, today):
        rng = self._rng
        n = num_stores

        brand_idx = rng.integers(0, len(BRAND_NAMES), size=n)
        brands = np.array([BRAND_NAMES[i] for i in brand_idx], dtype=object)
        blank_mask = rng.random(n) < 0.1
        brands[blank_mask] = None

        regions = rng.integers(1, 4, size=n)
        cities = rng.integers(1, 6, size=n)
        malls = rng.integers(1, 20, size=n)
        org_paths = [
            f"Region-{r}/City-{c}/Mall-{m}" for r, c, m in zip(regions, cities, malls)
        ]

        domain_idx = rng.integers(0, len(PRIVATE_DOMAIN_TYPES), size=n)
        private_types = [PRIVATE_DOMAIN_TYPES[i] for i in domain_idx]

        is_high = rng.random(n) < 0.5
        is_high[0] = True
        if n >= 2:
            is_high[1] = True
        other_types = rng.choice(NON_HIGH_VALUE_TYPES, size=n)
        a_value_types = np.where(is_high, HIGH_VALUE, other_types)

        opening_offsets = rng.integers(400, 1001, size=n)
        opening_dates = today - pd.to_timedelta(opening_offsets, unit="D")

        return pd.DataFrame(
            {
                "store_key": [f"SK{i:05d}" for i in range(1, n + 1)],
                "store_id": [f"S{i:04d}" for i in range(1, n + 1)],
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": private_types,
                "a_value_type": a_value_types,
                "opening_date": pd.to_datetime(np.asarray(opening_dates)),
            }
        )

    def _generate_sales(self, num_sales, store_df, warehouse_df, today):
        rng = self._rng
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        all_pos = np.arange(len(store_df))
        hv_pos = np.flatnonzero((store_df["a_value_type"] == HIGH_VALUE).to_numpy())
        if len(hv_pos) == 0:
            chosen = rng.choice(all_pos, size=num_sales)
        else:
            use_hv = rng.random(num_sales) < HIGH_VALUE_SALES_SHARE
            chosen = np.where(
                use_hv,
                rng.choice(hv_pos, size=num_sales),
                rng.choice(all_pos, size=num_sales),
            )

        openings = store_df["opening_date"].iloc[chosen].reset_index(drop=True)
        spans = (today - openings).dt.days.to_numpy().astype(np.int64)
        spans = np.maximum(spans, 1)
        offsets = rng.integers(0, spans)
        opening_np = openings.to_numpy()
        trans_np = opening_np + offsets.astype("timedelta64[D]")

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans_np),
                "store_key": store_df["store_key"].to_numpy()[chosen],
                "biz_id": rng.choice(warehouse_df["biz_id"].to_numpy(), size=num_sales),
                "amount": np.round(rng.uniform(50, 3000, size=num_sales), 2),
            }
        )

        # Inject realistic noise so that the cleansing steps have work to do.
        n = len(sales)
        k = max(1, int(round(n * NOISE_RATE)))
        perm = rng.permutation(n)
        g_null = perm[:k]
        g_nonpositive = perm[k:2 * k]
        g_early = perm[2 * k:3 * k]

        if len(g_null):
            sales.loc[g_null, "amount"] = np.nan
        if len(g_nonpositive):
            sales.loc[g_nonpositive, "amount"] = -10.0
        if len(g_early):
            early_offsets = rng.integers(1, 31, size=len(g_early)).astype("timedelta64[D]")
            early_dates = opening_np[g_early] - early_offsets
            sales.loc[g_early, "trans_date"] = pd.to_datetime(early_dates)

        dup_count = max(1, int(round(n * NOISE_RATE)))
        dup_idx = rng.integers(0, n, size=dup_count)
        duplicates = sales.iloc[dup_idx].copy()
        sales = pd.concat([sales, duplicates], ignore_index=True)

        sales = sales.iloc[rng.permutation(len(sales))].reset_index(drop=True)
        return sales[SALES_COLUMNS]
