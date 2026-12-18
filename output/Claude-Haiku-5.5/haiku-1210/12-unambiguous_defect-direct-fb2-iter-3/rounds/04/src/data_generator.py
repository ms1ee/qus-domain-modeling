"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store_df     : store dimension table
  * sales_df     : sales detail table
  * warehouse_df : warehouse information table
"""

import numpy as np
import pandas as pd


BRANDS = [
    "Luxe Atelier",
    "Aurora Jewelry",
    "Velvet Home",
    "Noble Timepiece",
    "Crystal Lane",
    "Maison Verte",
]

REGION_CITIES = {
    "North": ["Beijing", "Tianjin"],
    "South": ["Guangzhou", "Shenzhen"],
    "East": ["Shanghai", "Hangzhou"],
    "West": ["Chengdu", "Chongqing"],
}

RELEVANT_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat"]
OTHER_DOMAIN_TYPES = ["App", "Offline Community"]
VALUE_TYPES = ["High Value", "Medium Value", "Low Value"]
BUSINESS_GROUPS = ["BG01", "BG02", "BG03", "BG04"]
# Repository identifiers are plain names (no ".git" suffix) so they form a
# clean URI path segment in the detail links.
WAREHOUSE_REPOS = {
    "BG01": "wh-north-01",
    "BG02": "wh-south-01",
    "BG03": "wh-east-01",
    "BG04": "wh-west-01",
}


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
    STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
    ]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))

        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Store dimension table
    # ------------------------------------------------------------------ #
    def _generate_stores(self, n):
        rng = self._rng
        store_key = np.arange(1, n + 1)
        store_id = np.array([f"S{k:05d}" for k in store_key], dtype=object)

        brand = rng.choice(BRANDS, size=n).astype(object)
        missing_brand = rng.random(n) < 0.05
        brand[missing_brand] = None

        regions = rng.choice(list(REGION_CITIES.keys()), size=n)
        cities = np.array(
            [rng.choice(REGION_CITIES[str(r)]) for r in regions], dtype=object
        )
        org_path = np.array(
            [f"{str(r)}/{str(c)}/{sid}" for r, c, sid in zip(regions, cities, store_id)],
            dtype=object,
        )

        relevant_flag = rng.random(n) < 0.6
        domain = np.where(
            relevant_flag,
            rng.choice(RELEVANT_DOMAIN_TYPES, size=n),
            rng.choice(OTHER_DOMAIN_TYPES, size=n),
        ).astype(object)

        value_type = rng.choice(VALUE_TYPES, size=n, p=[0.4, 0.35, 0.25]).astype(object)
        # Guarantee at least one relevant high-value store.
        value_type[0] = "High Value"
        domain[0] = RELEVANT_DOMAIN_TYPES[0]

        opening = (
            pd.Timestamp("2019-01-01")
            + pd.to_timedelta(rng.integers(0, 730, size=n), unit="D")
        ).to_numpy()

        return pd.DataFrame(
            {
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": domain,
                "a_value_type": value_type,
                "opening_date": opening,
            },
            columns=self.STORE_COLUMNS,
        )

    # ------------------------------------------------------------------ #
    # Sales detail table
    # ------------------------------------------------------------------ #
    def _generate_sales(self, store_df, m):
        if m == 0:
            return pd.DataFrame(columns=self.SALES_COLUMNS)

        rng = self._rng
        hv_mask = (store_df["a_value_type"] == "High Value") & (
            store_df["private_domain_type"].isin(RELEVANT_DOMAIN_TYPES)
        )
        hv_keys = store_df.loc[hv_mask, "store_key"].to_numpy()
        all_keys = store_df["store_key"].to_numpy()
        pool_hv = hv_keys if len(hv_keys) else all_keys

        use_hv = rng.random(m) < 0.8
        keys = np.where(
            use_hv,
            rng.choice(pool_hv, size=m),
            rng.choice(all_keys, size=m),
        ).astype(int)

        opening = (
            store_df.set_index("store_key")["opening_date"].loc[keys].to_numpy()
        )

        now = pd.Timestamp.now().normalize()
        window_start = pd.DatetimeIndex(
            np.maximum(opening, (now - pd.Timedelta(days=1000)).to_datetime64())
        )
        span_days = np.maximum((now - window_start).days.to_numpy(), 1)
        offsets = np.floor(rng.random(m) * span_days).astype(np.int64)
        trans = window_start + pd.to_timedelta(offsets, unit="D")
        trans = pd.DatetimeIndex(trans).to_numpy()

        # Injected abnormal dates: earlier than store opening date.
        bad_date = rng.random(m) < 0.02
        trans[bad_date] = opening[bad_date] - np.timedelta64(30, "D")

        amount = np.round(rng.lognormal(mean=6.5, sigma=0.8, size=m), 2).astype(float)
        # Injected abnormal amounts: zero or negative.
        non_positive = rng.random(m) < 0.02
        amount[non_positive] = -np.abs(amount[non_positive]) * 0.0
        # Injected NULL amounts.
        null_amount = rng.random(m) < 0.03
        amount[null_amount] = np.nan

        biz = rng.choice(BUSINESS_GROUPS, size=m)

        return pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans),
                "store_key": keys,
                "amount": amount,
                "biz_id": biz,
            },
            columns=self.SALES_COLUMNS,
        )

    # ------------------------------------------------------------------ #
    # Warehouse information table
    # ------------------------------------------------------------------ #
    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": list(WAREHOUSE_REPOS.keys()),
                "git_repo": list(WAREHOUSE_REPOS.values()),
            },
            columns=self.WAREHOUSE_COLUMNS,
        )
