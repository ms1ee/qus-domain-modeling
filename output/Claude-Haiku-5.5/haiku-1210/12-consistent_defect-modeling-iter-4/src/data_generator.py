"""Simulated multi-source data generator for high-value store operations analytics.

Produces three pandas DataFrames that mimic the source tables described in the PRD:
store dimension table, sales detail table and warehouse information table.
"""

import datetime as dt

import numpy as np
import pandas as pd

BRANDS = ["Luxora", "Aurelle", "Maison Vert", "Noblique", "Chromia"]
PRIVATE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise Partner",
    "Online Affiliate",
]
NON_HIGH_VALUE_TYPES = ["Medium", "Low"]
REGIONS = ["East China", "North China", "South China", "West China"]
BIZ_IDS = [f"BIZ{i:03d}" for i in range(1, 6)]
HISTORY_DAYS = 730
OPENING_EARLIEST = pd.Timestamp("2018-01-01")
OPENING_LATEST = pd.Timestamp("2021-12-31")


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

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

        store_df = self._build_store_table(num_stores)
        warehouse_df = self._build_warehouse_table()
        sales_df = self._build_sales_table(num_stores, num_sales, store_df)
        return store_df, sales_df, warehouse_df

    def _build_store_table(self, num_stores):
        rng = self._rng
        opening_span = (OPENING_LATEST - OPENING_EARLIEST).days + 1
        records = []
        for i in range(num_stores):
            # The first store is always a valid high-value target store so that the
            # processing pipeline always has data to work with.
            is_high = i == 0 or rng.random() < 0.8
            a_value_type = "High" if is_high else str(rng.choice(NON_HIGH_VALUE_TYPES))
            private_type = (
                "Headquarters Direct" if i == 0 else str(rng.choice(PRIVATE_DOMAIN_TYPES))
            )
            brand = None if rng.random() < 0.05 else str(rng.choice(BRANDS))
            region = REGIONS[int(rng.integers(len(REGIONS)))]
            city_no = int(rng.integers(1, 9))
            opening = OPENING_EARLIEST + pd.Timedelta(days=int(rng.integers(opening_span)))
            records.append(
                {
                    "store_key": f"SK{i + 1:04d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": f"HQ/{region}/City-{city_no:02d}/Store-{i + 1:04d}",
                    "private_domain_type": private_type,
                    "a_value_type": a_value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(records)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _build_warehouse_table(self):
        return pd.DataFrame(
            {
                "biz_id": BIZ_IDS,
                "git_repo": [f"WH-{i + 1:02d}" for i in range(len(BIZ_IDS))],
            }
        )

    def _build_sales_table(self, num_stores, num_sales, store_df):
        rng = self._rng
        columns = ["trans_date", "store_key", "biz_id", "amount"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        # Every store gets at least one sale when there are enough sales.
        if num_sales >= num_stores:
            store_idx = np.concatenate(
                [
                    np.arange(num_stores),
                    rng.integers(0, num_stores, size=num_sales - num_stores),
                ]
            )
        else:
            store_idx = rng.choice(num_stores, size=num_sales, replace=False)
        rng.shuffle(store_idx)
        store_idx = store_idx.astype(int)
        n = len(store_idx)

        today = pd.Timestamp(dt.date.today())
        end = today - pd.Timedelta(days=1)
        start = end - pd.Timedelta(days=HISTORY_DAYS - 1)
        offsets = rng.integers(0, HISTORY_DAYS, size=n)
        trans = np.asarray(
            start + pd.to_timedelta(offsets, unit="D"), dtype="datetime64[ns]"
        )

        opening = np.asarray(
            pd.to_datetime(store_df["opening_date"]), dtype="datetime64[ns]"
        )[store_idx]
        store_keys = store_df["store_key"].to_numpy()[store_idx]

        amounts = np.round(rng.uniform(100.0, 3000.0, size=n), 2)
        roll = rng.random(n)

        # Injected dirty data for the cleansing stage.
        neg_mask = roll < 0.04
        amounts[neg_mask] = -np.round(amounts[neg_mask] * 0.1, 2)
        null_mask = (roll >= 0.04) & (roll < 0.07)
        amounts[null_mask] = np.nan
        pre_mask = (roll >= 0.07) & (roll < 0.10)
        trans[pre_mask] = opening[pre_mask] - np.timedelta64(15, "D")

        biz_ids = rng.choice(BIZ_IDS, size=n)

        sales_df = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans),
                "store_key": store_keys,
                "biz_id": biz_ids,
                "amount": amounts,
            }
        )

        # Inject duplicate rows for the deduplication stage.
        dup_n = max(1, int(round(0.05 * n)))
        dup_idx = rng.integers(0, n, size=dup_n)
        sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx]], ignore_index=True)
        sales_df = sales_df.iloc[rng.permutation(len(sales_df))].reset_index(drop=True)
        return sales_df[columns]
