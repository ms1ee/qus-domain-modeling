"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import date

import numpy as np
import pandas as pd

BRANDS = ["Luxora", "Aurelle", "Maison Verte", "Noble Thread", "Crest & Co", "Velvet Lane"]
REGIONS = ["East", "West", "North", "South"]
CITIES = ["Shanghai", "Beijing", "Shenzhen", "Chengdu", "Hangzhou", "Wuhan"]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
PRIVATE_DOMAIN_WEIGHTS = [0.4, 0.4, 0.2]
A_VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
A_VALUE_WEIGHTS = [0.5, 0.3, 0.2]
BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]
WAREHOUSE_CODES = ["WH-EAST-01", "WH-WEST-02", "WH-NORTH-03", "WH-SOUTH-04", "WH-CENTRAL-05"]
HISTORY_DAYS = 730
OPENING_START = pd.Timestamp("2018-01-01")
OPENING_SPAN_DAYS = 365 * 5


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")
        store_df = self._generate_store_dimension(num_stores)
        warehouse_df = self._generate_warehouse_info()
        sales_df = self._generate_sales_details(store_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _pick(self, options, size, p=None):
        return [str(x) for x in self._rng.choice(options, size=size, p=p)]

    def _generate_store_dimension(self, n):
        rng = self._rng
        store_key = np.arange(1, n + 1)
        store_id = [f"S{k:05d}" for k in store_key]
        brand = self._pick(BRANDS, n)
        for i in range(1, n):
            if rng.random() < 0.1:
                brand[i] = None  # missing brand, to be filled during cleansing
        regions = self._pick(REGIONS, n)
        cities = self._pick(CITIES, n)
        org_path = [f"HQ/{r}/{c}/{sid}" for r, c, sid in zip(regions, cities, store_id)]
        private = self._pick(PRIVATE_DOMAIN_TYPES, n, PRIVATE_DOMAIN_WEIGHTS)
        a_value = self._pick(A_VALUE_TYPES, n, A_VALUE_WEIGHTS)
        # Guarantee at least one qualifying high-value store.
        a_value[0] = "High Value"
        private[0] = "Headquarters Direct"
        offsets = rng.integers(0, OPENING_SPAN_DAYS, size=n)
        opening_date = (OPENING_START + pd.to_timedelta(offsets, unit="D")).values
        return pd.DataFrame({
            "store_key": store_key,
            "store_id": store_id,
            "brand_name": brand,
            "org_path": org_path,
            "private_domain_type": private,
            "a_value_type": a_value,
            "opening_date": opening_date,
        })

    def _generate_warehouse_info(self):
        return pd.DataFrame({
            "biz_id": BIZ_IDS,
            "git_repo": WAREHOUSE_CODES,
        })

    def _generate_sales_details(self, store_df, num):
        rng = self._rng
        n = len(store_df)
        keys = np.empty(num, dtype=np.int64)
        head = min(n, num)
        keys[:head] = store_df["store_key"].to_numpy()[:head]
        if num > head:
            keys[head:] = rng.choice(store_df["store_key"].to_numpy(), size=num - head)

        indexed = store_df.set_index("store_key")
        opening = pd.Series(pd.to_datetime(indexed.loc[keys, "opening_date"].to_numpy()))
        today = pd.Timestamp(date.today())
        window_start = today - pd.Timedelta(days=HISTORY_DAYS)
        starts = opening.where(opening >= window_start, window_start)
        spans = (today - starts).dt.days.clip(lower=1).to_numpy()
        offsets = rng.integers(0, spans)
        trans = starts.to_numpy() + pd.to_timedelta(offsets, unit="D").to_numpy()

        store_id_map = {int(k): sid for k, sid in zip(store_df["store_key"], store_df["store_id"])}
        sales = pd.DataFrame({
            "trans_date": pd.to_datetime(trans),
            "store_key": keys,
            "store_id": [store_id_map[int(k)] for k in keys],
            "amount": rng.uniform(50, 5000, size=num).round(2),
            "biz_id": self._pick(BIZ_IDS, num),
        })

        # Inject dirty records only after the first row of every store,
        # so the qualifying stores keep clean transactions.
        if num > head:
            cand = np.arange(head, num)
            n_dup = max(1, int(round(0.05 * len(cand))))
            dup_idx = rng.choice(cand, size=min(n_dup, len(cand)), replace=False)
            src = rng.integers(0, num, size=len(dup_idx))
            for col in ["trans_date", "biz_id", "store_id", "store_key"]:
                sales.loc[dup_idx, col] = sales[col].to_numpy()[src]

            rest = np.setdiff1d(cand, dup_idx)
            n_out = min(len(rest), max(3, int(round(0.1 * len(cand)))))
            out_idx = rng.choice(rest, size=n_out, replace=False) if n_out > 0 else np.array([], dtype=int)
            third = len(out_idx) // 3
            nan_idx = out_idx[:third]
            nonpos_idx = out_idx[third:2 * third]
            early_idx = out_idx[2 * third:]
            if len(nan_idx):
                sales.loc[nan_idx, "amount"] = np.nan
            if len(nonpos_idx):
                sales.loc[nonpos_idx, "amount"] = rng.choice([0.0, -25.0], size=len(nonpos_idx))
            if len(early_idx):
                back = pd.to_timedelta(rng.integers(1, 61, size=len(early_idx)), unit="D").to_numpy()
                sales.loc[early_idx, "trans_date"] = opening.to_numpy()[early_idx] - back

        return sales[["trans_date", "store_key", "store_id", "amount", "biz_id"]].reset_index(drop=True)
