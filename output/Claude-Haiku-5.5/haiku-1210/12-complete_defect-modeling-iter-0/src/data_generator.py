"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
    store_df      - store dimension table
    sales_df      - sales detail table (with intentional dirty records for cleansing)
    warehouse_df  - warehouse information table (business group -> warehouse code)
"""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Atelier",
    "Maison Orion",
    "Aurora Jewels",
    "Velvet Timepiece",
    "Crown and Oak",
    "Lumiere Beauty",
]

ORG_PATHS = [
    "HeadOffice/East/Shanghai",
    "HeadOffice/North/Beijing",
    "HeadOffice/South/Shenzhen",
    "HeadOffice/West/Chengdu",
    "HeadOffice/Central/Wuhan",
]

PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Official Account",
    "Community Group",
    "Mobile App",
]

NON_HIGH_VALUE_TYPES = ["Normal Value", "Low Value"]

WAREHOUSES = [
    ("BIZ001", "wh-repo-east-01"),
    ("BIZ002", "wh-repo-north-02"),
    ("BIZ003", "wh-repo-south-03"),
    ("BIZ004", "wh-repo-west-04"),
]

MISSING_BRAND_RATE = 0.08
OUTLIER_DATE_RATE = 0.03
NULL_AMOUNT_RATE = 0.02
NONPOSITIVE_AMOUNT_RATE = 0.02
DUPLICATE_RATE = 0.03
HISTORY_WINDOW_DAYS = 730
MIN_OPEN_AGE_DAYS = 60
MAX_OPEN_AGE_DAYS = 2000

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self):
        self._rng = np.random.default_rng()

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Store dimension
    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores, today):
        rng = self._rng
        n = num_stores

        store_keys = [f"SK{i + 1:05d}" for i in range(n)]
        store_ids = [f"S{i + 1:04d}" for i in range(n)]

        brands = np.array(
            [BRAND_NAMES[k] for k in rng.integers(0, len(BRAND_NAMES), n)],
            dtype=object,
        )
        missing_brand = rng.random(n) < MISSING_BRAND_RATE
        brands[missing_brand] = None

        org_paths = [ORG_PATHS[k] for k in rng.integers(0, len(ORG_PATHS), n)]
        domain_types = [
            PRIVATE_DOMAIN_TYPES[k]
            for k in rng.integers(0, len(PRIVATE_DOMAIN_TYPES), n)
        ]

        open_ages = rng.integers(MIN_OPEN_AGE_DAYS, MAX_OPEN_AGE_DAYS, n)
        opening = today - pd.to_timedelta(open_ages, unit="D")

        value_types = []
        for i in range(n):
            if i % 2 == 0:
                value_types.append("High Value")
            else:
                value_types.append(
                    NON_HIGH_VALUE_TYPES[int(rng.integers(0, len(NON_HIGH_VALUE_TYPES)))]
                )

        return pd.DataFrame(
            {
                "store_key": store_keys,
                "store_id": store_ids,
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": domain_types,
                "opening_date": pd.to_datetime(opening),
                "a_value_type": value_types,
            },
            columns=STORE_COLUMNS,
        )

    # ------------------------------------------------------------------ #
    # Warehouse information
    # ------------------------------------------------------------------ #
    def _generate_warehouses(self):
        return pd.DataFrame(WAREHOUSES, columns=WAREHOUSE_COLUMNS)

    # ------------------------------------------------------------------ #
    # Sales detail
    # ------------------------------------------------------------------ #
    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        rng = self._rng
        if num_sales == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        n_store = len(store_df)

        # Guarantee each store gets at least one transaction while there are enough sales.
        base_idx = np.empty(num_sales, dtype=int)
        head = min(num_sales, n_store)
        base_idx[:head] = np.arange(head)
        if num_sales > head:
            base_idx[head:] = rng.integers(0, n_store, num_sales - head)

        opening = (
            pd.to_datetime(store_df["opening_date"])
            .to_numpy()
            .astype("datetime64[ns]")[base_idx]
        )
        window_start = np.datetime64(
            pd.Timestamp(today) - pd.Timedelta(days=HISTORY_WINDOW_DAYS), "ns"
        )
        today64 = np.datetime64(pd.Timestamp(today), "ns")

        start = np.maximum(opening, window_start)
        start = np.minimum(start, today64)
        span_days = ((today64 - start) / np.timedelta64(1, "D")).astype(int)
        offsets = np.floor(rng.random(num_sales) * (span_days + 1)).astype(int)
        dates = start + offsets.astype("timedelta64[D]")

        # Outliers: transactions dated before the store opening date.
        outlier = rng.random(num_sales) < OUTLIER_DATE_RATE
        n_outlier = int(outlier.sum())
        if n_outlier > 0:
            back = rng.integers(1, 31, n_outlier).astype("timedelta64[D]")
            dates[outlier] = opening[outlier] - back

        amounts = np.round(rng.uniform(50.0, 3000.0, num_sales), 2)
        nonpos = rng.random(num_sales) < NONPOSITIVE_AMOUNT_RATE
        n_nonpos = int(nonpos.sum())
        if n_nonpos > 0:
            amounts[nonpos] = -np.round(rng.uniform(0.0, 100.0, n_nonpos), 2)
        null_amount = rng.random(num_sales) < NULL_AMOUNT_RATE
        amounts[null_amount] = np.nan

        wh_codes = warehouse_df["biz_id"].to_numpy()
        biz_ids = wh_codes[rng.integers(0, len(wh_codes), num_sales)]

        store_keys = store_df["store_key"].to_numpy()[base_idx]

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(dates),
                "store_key": store_keys,
                "amount": amounts,
                "biz_id": biz_ids,
            },
            columns=SALES_COLUMNS,
        )

        # Duplicated records (same biz_id + trans_date + store) for deduplication.
        dup_count = int(round(num_sales * DUPLICATE_RATE)) if num_sales >= 10 else 0
        if dup_count > 0:
            dup_idx = rng.integers(0, num_sales, dup_count)
            duplicates = sales.iloc[dup_idx].copy()
            sales = pd.concat([sales, duplicates], ignore_index=True)

        return sales.reset_index(drop=True)
