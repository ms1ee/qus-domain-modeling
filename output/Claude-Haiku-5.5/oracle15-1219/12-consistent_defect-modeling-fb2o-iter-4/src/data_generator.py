"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store_df     : store dimension table
  * sales_df     : sales detail table (includes a few deliberately dirty rows:
                   NULL amounts, non-positive amounts, pre-opening dates and
                   duplicated records, so the cleansing logic has work to do)
  * warehouse_df : business group -> warehouse repository mapping
"""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = [
    "Luxora",
    "Aurelle",
    "Maison Verde",
    "Crestline",
    "Velvet & Co",
    "Noir Atelier",
    "Solstice",
]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
PRIVATE_DOMAIN_PROBS = [0.4, 0.4, 0.2]
OTHER_VALUE_TYPES = ["Normal Value", "Low Value"]
REGIONS = ["East", "West", "North", "South"]
WAREHOUSE_COUNT = 5
DEFAULT_SEED = 42


class DataGenerator:
    """Generates reproducible simulated store, sales and warehouse tables."""

    def __init__(self, seed=DEFAULT_SEED):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now()).normalize()
        warehouse_df = self._generate_warehouse()
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _generate_warehouse(self):
        biz_ids = [f"BIZ{i:03d}" for i in range(1, WAREHOUSE_COUNT + 1)]
        repos = [f"git.retail.local/wh{i:02d}" for i in range(1, WAREHOUSE_COUNT + 1)]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": repos})

    def _generate_stores(self, num_stores, today):
        rng = self._rng
        rows = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one store that survives the filters.
                value_type = "High Value"
                domain_type = "Headquarters Direct"
            else:
                if rng.random() < 0.5:
                    value_type = "High Value"
                else:
                    value_type = OTHER_VALUE_TYPES[int(rng.integers(0, len(OTHER_VALUE_TYPES)))]
                domain_type = PRIVATE_DOMAIN_TYPES[
                    int(rng.choice(len(PRIVATE_DOMAIN_TYPES), p=PRIVATE_DOMAIN_PROBS))
                ]

            if rng.random() < 0.1:
                brand = None  # missing brand, to be filled during cleansing
            else:
                brand = BRANDS[int(rng.integers(0, len(BRANDS)))]

            region = REGIONS[int(rng.integers(0, len(REGIONS)))]
            org_path = f"HQ/{region}/Region{int(rng.integers(1, 6))}"
            opening = today - pd.Timedelta(days=int(rng.integers(400, 1000)))

            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain_type,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )

        store_df = pd.DataFrame(rows)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        rng = self._rng
        columns = ["store_key", "biz_id", "trans_date", "amount"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        n = num_sales
        idx = rng.integers(0, len(store_df), size=n)
        store_keys = store_df["store_key"].to_numpy()[idx]
        openings = store_df["opening_date"].to_numpy(dtype="datetime64[ns]")[idx]
        today_np = today.to_datetime64()

        spans = ((today_np - openings) / np.timedelta64(1, "D")).astype(int)
        offsets = np.floor(rng.random(n) * (spans + 1)).astype(int)
        trans = openings + offsets.astype("timedelta64[D]")

        amounts = np.round(rng.uniform(50.0, 5000.0, n), 2).astype(float)
        biz_ids = warehouse_df["biz_id"].to_numpy()[
            rng.integers(0, len(warehouse_df), size=n)
        ]

        # Inject dirty data for the cleansing stage.
        k = int(round(n * 0.03))
        if k > 0:
            pos = rng.choice(n, size=min(n, 3 * k), replace=False)
            groups = np.array_split(pos, 3)
            # NULL amounts
            amounts[groups[0]] = np.nan
            # non-positive amounts
            amounts[groups[1]] = 0.0
            # transaction dates before the store opening date
            if len(groups[2]) > 0:
                back_days = rng.integers(1, 31, size=len(groups[2])).astype("timedelta64[D]")
                trans[groups[2]] = openings[groups[2]] - back_days

        sales_df = pd.DataFrame(
            {
                "store_key": store_keys,
                "biz_id": biz_ids,
                "trans_date": pd.to_datetime(trans),
                "amount": amounts,
            }
        )

        # Inject duplicated records (same biz_id + trans_date + store).
        dup_count = int(round(n * 0.02))
        if dup_count > 0:
            dup_idx = rng.choice(n, size=min(n, dup_count), replace=False)
            sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx]], ignore_index=True)

        sales_df = sales_df.iloc[rng.permutation(len(sales_df))].reset_index(drop=True)
        return sales_df[columns]
