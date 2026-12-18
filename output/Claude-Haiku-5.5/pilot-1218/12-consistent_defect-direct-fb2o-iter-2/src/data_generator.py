"""Simulated multi-source data generation for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = [
    "Luxora",
    "Aurelle",
    "Maison Noir",
    "Velvet & Co",
    "Eterna",
    "Crestline",
    "Solace",
    "Ondine",
]
REGIONS = ["East", "West", "North", "South", "Central"]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
OTHER_VALUE_TYPES = ["Normal", "Low Value"]
HIGH_VALUE_TAG = "High Value"
GUARANTEED_SALES = 10  # the first sales rows always belong to the first (high-value) store
STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        now = pd.Timestamp(datetime.now()).normalize()

        warehouse_df = self._make_warehouses(num_stores)
        store_df = self._make_stores(num_stores, now)
        sales_df = self._make_sales(store_df, warehouse_df, num_sales, now)
        return store_df, sales_df, warehouse_df

    def _make_warehouses(self, num_stores):
        count = max(2, min(10, num_stores // 2 + 1))
        return pd.DataFrame(
            {
                "biz_id": [f"BG{i + 1:03d}" for i in range(count)],
                "git_repo": [f"wh-{i + 1:03d}" for i in range(count)],
            },
            columns=WAREHOUSE_COLUMNS,
        )

    def _make_stores(self, num_stores, now):
        rng = self._rng
        rows = []
        for i in range(num_stores):
            if i == 0:
                value_type = HIGH_VALUE_TAG
                domain = "Headquarters Direct"
                opening = now - pd.Timedelta(days=600)
                brand = BRANDS[0]
            else:
                if rng.random() < 0.4:
                    value_type = HIGH_VALUE_TAG
                else:
                    value_type = OTHER_VALUE_TYPES[int(rng.integers(len(OTHER_VALUE_TYPES)))]
                domain = PRIVATE_DOMAIN_TYPES[int(rng.integers(len(PRIVATE_DOMAIN_TYPES)))]
                opening = now - pd.Timedelta(days=int(rng.integers(400, 1500)))
                brand = BRANDS[int(rng.integers(len(BRANDS)))]
                if rng.random() < 0.05:
                    brand = None  # simulate missing brand information
            region = REGIONS[int(rng.integers(len(REGIONS)))]
            city = int(rng.integers(1, 20))
            rows.append(
                {
                    "store_key": i + 1,
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": f"{region}/City-{city:02d}/Store-{i + 1:05d}",
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _make_sales(self, store_df, warehouse_df, num_sales, now):
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        rng = self._rng
        n_stores = len(store_df)
        keys = store_df["store_key"].to_numpy()
        openings = pd.DatetimeIndex(store_df["opening_date"])
        is_high = (store_df["a_value_type"] == HIGH_VALUE_TAG).to_numpy()
        biz_ids = warehouse_df["biz_id"].to_numpy()

        records = []
        for k in range(num_sales):
            if k < min(num_sales, GUARANTEED_SALES):
                idx = 0
            else:
                idx = int(rng.integers(n_stores))
            opening = pd.Timestamp(openings[idx])
            span = max(1, (now - opening).days)
            trans = opening + pd.Timedelta(days=int(rng.integers(0, span)))
            factor = 1.5 if is_high[idx] else 0.8
            amount = float(round(rng.lognormal(7.5, 0.7) * factor, 2))

            if k >= GUARANTEED_SALES:
                r = rng.random()
                if r < 0.05:
                    # transaction before store opening (outlier)
                    trans = opening - pd.Timedelta(days=int(rng.integers(1, 60)))
                elif r < 0.08:
                    # non-positive amount (outlier)
                    amount = 0.0 if rng.random() < 0.5 else -amount
                elif r < 0.11:
                    # missing amount
                    amount = np.nan

            biz = biz_ids[int(rng.integers(len(biz_ids)))]
            records.append((trans.normalize(), int(keys[idx]), amount, str(biz)))

        sales = pd.DataFrame(records, columns=SALES_COLUMNS)

        # inject duplicate records sharing the composite key (biz_id, trans_date, store)
        valid = sales[sales["amount"].notna() & (sales["amount"] > 0)]
        n_dup = int(round(num_sales * 0.05))
        if n_dup > 0 and not valid.empty:
            picks = valid.sample(n=n_dup, replace=True, random_state=int(rng.integers(1, 2**31 - 1)))
            dup = picks.copy()
            dup["amount"] = (dup["amount"].to_numpy() * rng.uniform(0.9, 1.1, len(dup))).round(2)
            sales = pd.concat([sales, dup], ignore_index=True)

        sales = sales.iloc[rng.permutation(len(sales))].reset_index(drop=True)
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = sales["amount"].astype(float)
        sales["store_key"] = sales["store_key"].astype(int)
        return sales[SALES_COLUMNS]
