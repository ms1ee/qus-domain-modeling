"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames that mimic the store dimension table,
the sales detail table and the warehouse information table described in the PRD.
The generated data intentionally contains a few dirty records (missing brand names,
NULL / non-positive amounts, transactions before the opening date and duplicates)
so that the cleansing logic of the DataProcessor can be exercised.
"""

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Avenue",
    "Aurora Jewelry",
    "Velvet Atelier",
    "Crown Watch Co",
    "Maison Blanche",
    "Silk Road Boutique",
]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/East/Hangzhou",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]
PRIVATE_DOMAIN_TYPES = ["Member Mall", "Mini Program", "App", "WeCom"]
BUSINESS_GROUPS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004"]
WAREHOUSE_CODES = ["WH-SH-01", "WH-BJ-02", "WH-SZ-03", "WH-CD-04"]

HIGH_VALUE = "High Value"
OTHER_VALUE_TYPES = ["Normal", "Low Value"]

OPENING_START = pd.Timestamp("2019-01-01")
OPENING_SPAN_DAYS = 900
DATA_END = pd.Timestamp("2024-12-31")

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

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Store dimension table
    # ------------------------------------------------------------------ #
    def _generate_stores(self, n):
        rng = self._rng
        keys = np.arange(1, n + 1, dtype=int)

        brands = []
        for _ in range(n):
            if rng.random() < 0.1:
                brands.append(None)  # dirty record: missing brand name
            else:
                brands.append(BRAND_NAMES[int(rng.integers(len(BRAND_NAMES)))])

        offsets = rng.integers(0, OPENING_SPAN_DAYS, size=n)
        openings = pd.to_datetime(
            [OPENING_START + pd.Timedelta(days=int(d)) for d in offsets]
        )

        value_types = []
        for i in range(n):
            if i % 2 == 0:
                value_types.append(HIGH_VALUE)
            else:
                value_types.append(
                    OTHER_VALUE_TYPES[int(rng.integers(len(OTHER_VALUE_TYPES)))]
                )

        org_paths = [ORG_PATHS[int(rng.integers(len(ORG_PATHS)))] for _ in range(n)]
        domains = [
            PRIVATE_DOMAIN_TYPES[int(rng.integers(len(PRIVATE_DOMAIN_TYPES)))]
            for _ in range(n)
        ]

        return pd.DataFrame(
            {
                "store_key": keys,
                "store_id": [f"S{k:05d}" for k in keys],
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": domains,
                "opening_date": openings,
                "a_value_type": value_types,
            },
            columns=STORE_COLUMNS,
        )

    # ------------------------------------------------------------------ #
    # Warehouse information table
    # ------------------------------------------------------------------ #
    def _generate_warehouses(self):
        return pd.DataFrame(
            {"biz_id": BUSINESS_GROUPS, "git_repo": WAREHOUSE_CODES},
            columns=WAREHOUSE_COLUMNS,
        )

    # ------------------------------------------------------------------ #
    # Sales detail table
    # ------------------------------------------------------------------ #
    def _generate_sales(self, n, store_df, warehouse_df):
        rng = self._rng
        if n == 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        # Some of the n requested rows are exact duplicates of others, so the
        # total number of returned sales rows equals the requested n.
        dup_count = min(max(1, n // 20), n // 2)
        base_count = n - dup_count

        high_value = store_df[store_df["a_value_type"] == HIGH_VALUE]
        pool = high_value if not high_value.empty else store_df
        biz_list = warehouse_df["biz_id"].tolist()

        rows = []
        for _ in range(base_count):
            # Mostly transactions of high-value stores, a few of other stores.
            source = pool if rng.random() < 0.9 else store_df
            store = source.iloc[int(rng.integers(len(source)))]

            opening = pd.Timestamp(store["opening_date"])
            span = max(1, (DATA_END - opening).days)
            trans_date = opening + pd.Timedelta(days=int(rng.integers(0, span + 1)))
            amount = round(float(rng.uniform(50, 5000)), 2)

            roll = rng.random()
            if roll < 0.03:
                amount = None  # dirty record: NULL amount
            elif roll < 0.06:
                amount = -abs(amount) if rng.random() < 0.5 else 0.0  # non-positive
            elif roll < 0.09:
                # dirty record: transaction before the store opening date
                trans_date = opening - pd.Timedelta(days=int(rng.integers(1, 60)))

            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": int(store["store_key"]),
                    "amount": amount,
                    "biz_id": biz_list[int(rng.integers(len(biz_list)))],
                }
            )

        sales_df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"])
        sales_df["store_key"] = sales_df["store_key"].astype(int)

        # Dirty records: exact duplicates of existing rows.
        if dup_count > 0:
            duplicates = sales_df.sample(
                n=dup_count, random_state=int(rng.integers(1, 2**31 - 1))
            )
            sales_df = pd.concat([sales_df, duplicates], ignore_index=True)
        return sales_df.reset_index(drop=True)
