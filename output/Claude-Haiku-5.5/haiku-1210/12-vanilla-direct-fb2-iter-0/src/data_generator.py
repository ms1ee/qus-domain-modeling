"""Simulated multi-source data generator for the high-value store analytics tool.

Produces three pandas DataFrames that stand in for the source systems:
  * store dimension table  (store_key, store_id, brand_name, org_path,
                            private_domain_type, a_value_type, opening_date)
  * sales detail table     (trans_date, store_key, store_id, amount, biz_id)
  * warehouse table        (biz_id, git_repo)

The sales table intentionally contains dirty records (missing amounts,
non-positive amounts, transactions before opening, duplicates) so that the
cleansing logic in the data processor has real work to do.
"""

import numpy as np
import pandas as pd

BRANDS = [
    "Luxora",
    "Maison Bleu",
    "Aurelle",
    "Velvet Atelier",
    "Noble Crest",
    "Opulence Co",
]
REGIONS = ["East", "West", "North", "South", "Central"]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise", "Online Partner"]
A_VALUE_TYPES = ["High Value", "Standard", "Low Value"]
A_VALUE_PROBS = [0.5, 0.3, 0.2]
BUSINESS_GROUPS = ["BG01", "BG02", "BG03", "BG04"]
OPENING_START = pd.Timestamp("2019-01-01")
OPENING_SPAN_DAYS = 1461


class DataGenerator:
    """Creates simulated store, sales and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed

    def generate_all_data(self, num_stores=10, num_sales=100):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        rng = np.random.default_rng(self.seed)
        today = pd.Timestamp.now().normalize()

        store_df = self._generate_stores(num_stores, rng, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales, rng, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Store dimension table
    # ------------------------------------------------------------------
    def _generate_stores(self, n, rng, today):
        keys = np.arange(1, n + 1, dtype=np.int64)

        brands = rng.choice(BRANDS, size=n).astype(object)
        missing_brand = rng.random(n) < 0.1
        brands[missing_brand] = None

        regions = rng.choice(REGIONS, size=n)
        districts = rng.integers(1, 6, size=n)
        org_path = [
            f"Group/{regions[i]}/District-{districts[i]}/Store-{int(keys[i]):04d}"
            for i in range(n)
        ]

        domains = rng.choice(PRIVATE_DOMAIN_TYPES, size=n).astype(object)
        # Guarantee at least one store that passes the private-domain filter.
        domains[0] = "Headquarters Direct"
        if n > 1:
            domains[1] = "Regional Focus"

        value_types = rng.choice(A_VALUE_TYPES, size=n, p=A_VALUE_PROBS).astype(object)
        # Guarantee at least one high-value store.
        value_types[0] = "High Value"

        offsets = rng.integers(0, OPENING_SPAN_DAYS, size=n)
        opening = (OPENING_START + pd.to_timedelta(offsets, unit="D")).values
        cap = np.datetime64(today - pd.Timedelta(days=400))
        opening = np.minimum(opening, cap)

        return pd.DataFrame(
            {
                "store_key": keys,
                "store_id": [f"ST{int(k):05d}" for k in keys],
                "brand_name": brands,
                "org_path": org_path,
                "private_domain_type": domains,
                "a_value_type": value_types,
                "opening_date": pd.to_datetime(opening),
            }
        )

    # ------------------------------------------------------------------
    # Warehouse information table
    # ------------------------------------------------------------------
    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": BUSINESS_GROUPS,
                "git_repo": [f"retail-ops/warehouse-{b.lower()}" for b in BUSINESS_GROUPS],
            }
        )

    # ------------------------------------------------------------------
    # Sales detail table
    # ------------------------------------------------------------------
    def _generate_sales(self, store_df, num_sales, rng, today):
        cols = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=cols)

        n = len(store_df)
        base = min(n, num_sales)

        # The first `base` rows are clean round-robin transactions so that
        # every store has at least one valid record.
        idx = np.empty(num_sales, dtype=np.int64)
        idx[:base] = np.arange(base)
        if num_sales > base:
            idx[base:] = rng.integers(0, n, size=num_sales - base)

        open_arr = store_df["opening_date"].values[idx]
        today64 = np.datetime64(today, "ns")
        spans = ((today64 - open_arr) / np.timedelta64(1, "D")).astype(np.int64)
        spans = np.maximum(spans, 1)
        offsets = (rng.random(num_sales) * spans).astype(np.int64)
        trans = open_arr + offsets.astype("timedelta64[D]")

        amount = np.round(rng.uniform(50, 5000, num_sales), 2).astype(float)
        biz_choices = np.array(BUSINESS_GROUPS, dtype=object)
        biz = biz_choices[rng.integers(0, len(BUSINESS_GROUPS), size=num_sales)]
        keys = store_df["store_key"].values[idx].astype(np.int64)
        sids = store_df["store_id"].values[idx]

        # Inject dirty records only into rows after the clean round-robin block.
        candidates = np.arange(base, num_sales)
        if candidates.size:
            null_idx = candidates[rng.random(candidates.size) < 0.03]
            amount[null_idx] = np.nan

            neg_idx = candidates[rng.random(candidates.size) < 0.03]
            amount[neg_idx] = -amount[neg_idx]

            early_idx = candidates[rng.random(candidates.size) < 0.02]
            if early_idx.size:
                days = rng.integers(1, 60, size=early_idx.size)
                trans[early_idx] = open_arr[early_idx] - days.astype("timedelta64[D]")

        # Duplicated transactions (same biz_id + trans_date + store_id).
        n_dup = max(1, int(round(num_sales * 0.03)))
        dup_src = rng.integers(0, base, size=n_dup)

        trans_full = np.concatenate([trans, trans[dup_src]])
        keys_full = np.concatenate([keys, keys[dup_src]])
        sids_full = np.concatenate([sids, sids[dup_src]])
        amount_full = np.concatenate([amount, amount[dup_src]])
        biz_full = np.concatenate([biz, biz[dup_src]])

        df = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans_full),
                "store_key": keys_full,
                "store_id": sids_full,
                "amount": amount_full,
                "biz_id": biz_full,
            }
        )
        df = df.iloc[rng.permutation(len(df))].reset_index(drop=True)
        return df[cols]
