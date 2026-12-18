"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd


BRANDS = [
    "Luxora",
    "Maison Verde",
    "Aurelia",
    "Noble Thread",
    "Crestline",
    "Velour & Co",
    "Ember Lane",
]
ORG_REGIONS = ["East", "West", "North", "South", "Central"]
PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "App Membership",
    "Community Group",
]
BASE_OPENING_DATE = pd.Timestamp("2018-01-01")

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
    """Generates simulated store dimension, sales detail and warehouse tables.

    The generated data intentionally contains dirty records (NULL amounts,
    non-positive amounts, transactions before opening date and duplicated rows)
    so that the cleansing logic of DataProcessor can be exercised. Every
    high-value store is guaranteed at least one clean sales record whenever
    there are enough sales rows, so the processed output is never empty.
    """

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 1:
            raise ValueError("num_sales must be at least 1")

        store_df = self._generate_store_table(num_stores)
        warehouse_df = self._generate_warehouse_table()
        sales_df = self._generate_sales_table(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_store_table(self, n):
        rng = self.rng
        rows = []
        for i in range(n):
            store_key = i + 1
            store_id = f"S{store_key:04d}"
            # The first store is always high value so that the pipeline never ends empty.
            is_high = (i == 0) or (rng.random() < 0.5)
            brand = BRANDS[int(rng.integers(len(BRANDS)))]
            if rng.random() < 0.05:
                brand = None  # missing brand, to be filled with a default later
            region = ORG_REGIONS[int(rng.integers(len(ORG_REGIONS)))]
            org_path = f"{region}/City{int(rng.integers(1, 8))}/{store_id}"
            private_domain = PRIVATE_DOMAIN_TYPES[int(rng.integers(len(PRIVATE_DOMAIN_TYPES)))]
            opening = BASE_OPENING_DATE + pd.Timedelta(days=int(rng.integers(0, 1000)))
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_domain,
                    "a_value_type": "High Value" if is_high else "Regular",
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_warehouse_table(self):
        rows = []
        for k in range(1, 6):
            rows.append({"biz_id": f"BIZ{k:03d}", "git_repo": f"wh-repo-{k:02d}"})
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales_table(self, store_df, warehouse_df, n):
        rng = self.rng
        now = pd.Timestamp.now().normalize()

        # Assign the first sales rows to high-value stores so each one has data.
        high_idx = np.where(store_df["a_value_type"].to_numpy() == "High Value")[0]
        store_idx = rng.integers(0, len(store_df), size=n)
        guaranteed = min(len(high_idx), n)
        if guaranteed > 0:
            store_idx[:guaranteed] = high_idx[:guaranteed]
        protected = np.zeros(n, dtype=bool)
        protected[:guaranteed] = True

        store_keys = store_df["store_key"].to_numpy()[store_idx]
        opening = pd.to_datetime(store_df["opening_date"]).to_numpy()[store_idx]

        span = np.maximum(
            (np.datetime64(now.to_datetime64()) - opening).astype("timedelta64[D]").astype(int),
            1,
        )
        offset = np.floor(rng.random(n) * span).astype(int)
        trans = opening + offset.astype("timedelta64[D]")

        # ~2% of transactions happen before the store opening date (outliers)
        early = (rng.random(n) < 0.02) & ~protected
        back = rng.integers(1, 31, size=n).astype("timedelta64[D]")
        trans = np.where(early, opening - back, trans)

        raw = np.round(rng.uniform(50, 15000, n), 2)
        # ~2% of amounts are non-positive (outliers)
        negative = (rng.random(n) < 0.02) & ~protected
        amount = np.where(negative, -raw * rng.random(n), raw).astype(float)
        # ~3% of amounts are NULL
        null_mask = (rng.random(n) < 0.03) & ~protected
        amount[null_mask] = np.nan

        wh_ids = warehouse_df["biz_id"].to_numpy()
        biz_ids = wh_ids[rng.integers(0, len(wh_ids), size=n)]

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans),
                "store_key": store_keys,
                "amount": amount,
                "biz_id": biz_ids,
            }
        )

        # ~3% exact duplicate rows to exercise deduplication
        dup_n = min(n, max(1, int(round(n * 0.03))))
        dup_idx = rng.choice(n, size=dup_n, replace=False)
        sales = pd.concat([sales, sales.iloc[dup_idx]], ignore_index=True)
        sales = sales.sample(frac=1, random_state=self.seed).reset_index(drop=True)
        return sales[SALES_COLUMNS]
