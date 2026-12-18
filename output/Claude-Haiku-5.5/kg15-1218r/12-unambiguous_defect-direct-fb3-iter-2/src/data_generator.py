"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Atelier",
    "Maison Orion",
    "Aurelia Jewels",
    "Velvet Crown",
    "Noble Thread",
]
PRIVATE_DOMAIN_TYPES = [
    "Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "Legacy Channel",
]
RELEVANT_PRIVATE_DOMAIN_TYPES = [
    "Mini Program",
    "Official Account",
    "Enterprise WeChat",
]
NON_HIGH_VALUE_TYPES = ["Medium Value", "Mass"]
WAREHOUSE_COUNT = 5
MIN_OPENING_AGE_DAYS = 180
MAX_OPENING_AGE_DAYS = 1460
AMOUNT_MIN = 20.0
AMOUNT_MAX = 800.0

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["store_key", "store_id", "biz_id", "trans_date", "amount"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)
        self._seed_for_sampling = int(self._rng.integers(0, 2**31 - 1))

    def generate_all_data(self, num_stores, num_sales):
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)
        now = datetime.now()
        store_df = self._generate_stores(num_stores, now)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, now)
        return store_df, sales_df, warehouse_df

    def _pick(self, options):
        return options[int(self._rng.integers(0, len(options)))]

    def _generate_stores(self, num_stores, now):
        today = pd.Timestamp(now.date())
        rows = []
        for i in range(1, num_stores + 1):
            if i == 1:
                a_type = "High Value"
                pdt = RELEVANT_PRIVATE_DOMAIN_TYPES[0]
            elif i % 2 == 0:
                a_type = "High Value"
                pdt = self._pick(PRIVATE_DOMAIN_TYPES)
            else:
                a_type = self._pick(NON_HIGH_VALUE_TYPES)
                pdt = self._pick(PRIVATE_DOMAIN_TYPES)
            brand = None if self._rng.random() < 0.1 else self._pick(BRANDS)
            org_path = (
                f"Group{int(self._rng.integers(1, 4))}"
                f"/Region{int(self._rng.integers(1, 6))}"
                f"/City{int(self._rng.integers(1, 10))}"
            )
            age_days = int(self._rng.integers(MIN_OPENING_AGE_DAYS, MAX_OPENING_AGE_DAYS + 1))
            opening = today - pd.Timedelta(days=age_days)
            rows.append(
                {
                    "store_key": i,
                    "store_id": f"S{i:05d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": pdt,
                    "a_value_type": a_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_warehouses(self):
        rows = [
            {"biz_id": f"BG{i:03d}", "git_repo": f"warehouse-{i:02d}"}
            for i in range(1, WAREHOUSE_COUNT + 1)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, num_sales, now):
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        today = pd.Timestamp(now.date())
        pos = self._rng.integers(0, len(store_df), size=num_sales)
        stores = store_df.iloc[pos].reset_index(drop=True)
        openings_np = pd.to_datetime(stores["opening_date"]).to_numpy().astype("datetime64[ns]")
        spans = (today - pd.to_datetime(stores["opening_date"])).dt.days.to_numpy()
        spans = np.maximum(spans, 1)
        offsets = np.floor(self._rng.random(num_sales) * spans).astype(int)
        dates = openings_np + offsets.astype("timedelta64[D]")
        amounts = np.round(self._rng.uniform(AMOUNT_MIN, AMOUNT_MAX, num_sales), 2).astype(float)
        biz_pos = self._rng.integers(0, len(warehouse_df), size=num_sales)
        biz_ids = warehouse_df["biz_id"].to_numpy()[biz_pos]

        # Inject dirty records so that cleansing rules have work to do.
        k = min(num_sales, max(1, num_sales // 20))
        chosen = self._rng.choice(num_sales, size=k, replace=False)
        parts = np.array_split(chosen, 3)
        idx_null, idx_neg, idx_early = parts[0], parts[1], parts[2]
        amounts[idx_null] = np.nan
        if len(idx_neg) > 0:
            amounts[idx_neg] = -np.round(self._rng.uniform(0, 50, len(idx_neg)), 2)
        if len(idx_early) > 0:
            back = self._rng.integers(1, 90, size=len(idx_early)).astype("timedelta64[D]")
            dates[idx_early] = openings_np[idx_early] - back

        sales = pd.DataFrame(
            {
                "store_key": stores["store_key"].to_numpy(),
                "store_id": stores["store_id"].to_numpy(),
                "biz_id": biz_ids,
                "trans_date": pd.to_datetime(dates),
                "amount": amounts,
            }
        )

        # Inject duplicate transaction records (same biz_id + trans_date + store_id).
        dup_count = min(len(sales), max(1, num_sales // 25))
        dups = sales.sample(n=dup_count, random_state=self._seed_for_sampling)
        sales = pd.concat([sales, dups], ignore_index=True)
        sales = sales.sample(frac=1, random_state=self._seed_for_sampling).reset_index(drop=True)
        return sales[SALES_COLUMNS]
