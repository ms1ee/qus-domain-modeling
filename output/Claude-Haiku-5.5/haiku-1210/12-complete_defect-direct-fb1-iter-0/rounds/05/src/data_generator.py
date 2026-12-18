"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store_df     - store dimension table
  * sales_df     - sales detail table (includes deliberately dirty records:
                   missing amounts, non-positive amounts, pre-opening dates,
                   and exact duplicates, so the cleansing steps have work to do)
  * warehouse_df - warehouse information table (biz_id -> git_repo)
"""

import numpy as np
import pandas as pd


class DataGenerator:
    BRANDS = [
        "Luxe Mode",
        "Aurora Jewels",
        "Velvet Home",
        "Noble Watch",
        "Crest Beauty",
        "Ivory Atelier",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/South/Guangzhou",
        "HQ/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = ["Member Mall", "Mini Program", "App", "Official Account"]
    VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
    VALUE_PROBS = [0.5, 0.3, 0.2]

    OPENING_START = pd.Timestamp("2018-01-01")
    OPENING_SPAN_DAYS = 5 * 365
    TRANS_UPPER_BOUND = pd.Timestamp("2024-12-31")

    def __init__(self, seed: int = 42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores: int, num_sales: int):
        """Return (store_df, sales_df, warehouse_df).

        sales_df contains exactly num_sales rows, of which roughly 5% are
        exact duplicates of other rows.
        """
        num_stores = max(1, int(num_stores))
        num_sales = max(1, int(num_sales))
        rng = self.rng

        # ---------------- warehouse table ----------------
        num_biz = max(2, min(5, num_stores))
        biz_ids = [f"BG{i:02d}" for i in range(1, num_biz + 1)]
        warehouse_df = pd.DataFrame({
            "biz_id": biz_ids,
            "git_repo": [f"git-repo-{i:02d}" for i in range(1, num_biz + 1)],
        })

        # ---------------- store dimension table ----------------
        store_keys = np.arange(1, num_stores + 1, dtype=np.int64)
        store_ids = [f"S{k:05d}" for k in store_keys]

        brand_names = rng.choice(self.BRANDS, size=num_stores).astype(object)
        missing_mask = rng.random(num_stores)
        brand_names[missing_mask < 0.10] = None
        brand_names[(missing_mask >= 0.10) & (missing_mask < 0.15)] = ""

        value_types = rng.choice(self.VALUE_TYPES, size=num_stores, p=self.VALUE_PROBS)
        value_types = value_types.astype(object)
        value_types[0] = "High Value"  # guarantee at least one high-value store

        opening_dates = self.OPENING_START + pd.to_timedelta(
            rng.integers(0, self.OPENING_SPAN_DAYS, size=num_stores), unit="D"
        )

        store_df = pd.DataFrame({
            "store_key": store_keys,
            "store_id": store_ids,
            "brand_name": brand_names,
            "org_path": rng.choice(self.ORG_PATHS, size=num_stores),
            "private_domain_type": rng.choice(self.PRIVATE_DOMAIN_TYPES, size=num_stores),
            "a_value_type": value_types,
            "opening_date": pd.to_datetime(opening_dates),
        })

        # ---------------- sales detail table ----------------
        # Exactly num_sales rows in total: n_base unique rows + num_dup duplicates.
        num_dup = max(1, int(round(0.05 * num_sales))) if num_sales >= 2 else 0
        n_base = num_sales - num_dup

        high_keys = store_df.loc[store_df["a_value_type"] == "High Value", "store_key"].to_numpy()
        sale_keys = np.empty(n_base, dtype=np.int64)
        for i in range(n_base):
            if i < len(high_keys):
                sale_keys[i] = high_keys[i]  # each high-value store gets at least one sale
            else:
                sale_keys[i] = rng.choice(store_keys)

        opening_lookup = store_df.set_index("store_key")["opening_date"]
        sale_openings = pd.to_datetime(opening_lookup.loc[sale_keys].to_numpy())

        # offsets before 0 produce pre-opening (outlier) transactions
        offsets = rng.integers(-60, 1200, size=n_base)
        trans_raw = pd.Series(pd.DatetimeIndex(sale_openings) + pd.to_timedelta(offsets, unit="D"))
        trans_dates = trans_raw.clip(upper=self.TRANS_UPPER_BOUND).dt.normalize().to_numpy()

        amounts = rng.uniform(20.0, 3000.0, size=n_base).round(2)
        dirty = rng.random(n_base)
        amounts[dirty < 0.03] = np.nan                       # missing amount
        neg_mask = (dirty >= 0.03) & (dirty < 0.06)
        amounts[neg_mask] = -np.abs(amounts[neg_mask])       # non-positive amount
        zero_mask = (dirty >= 0.06) & (dirty < 0.07)
        amounts[zero_mask] = 0.0

        base = pd.DataFrame({
            "trans_date": pd.to_datetime(trans_dates),
            "store_key": sale_keys,
            "amount": amounts.astype(float),
            "biz_id": rng.choice(biz_ids, size=n_base),
        })

        # exact duplicates (copies of existing base rows) to exercise deduplication
        if num_dup > 0:
            dup_idx = rng.integers(0, n_base, size=num_dup)
            sales_df = pd.concat([base, base.iloc[dup_idx]], ignore_index=True)
        else:
            sales_df = base
        sales_df = sales_df.iloc[rng.permutation(len(sales_df))].reset_index(drop=True)

        return store_df, sales_df, warehouse_df
