"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd

RELEVANT_PRIVATE_DOMAIN_TYPES = ["Community", "Mini Program", "Official Account"]
ALL_PRIVATE_DOMAIN_TYPES = RELEVANT_PRIVATE_DOMAIN_TYPES + ["Live Stream"]
VALUE_TYPES = ["High Value", "Standard", "Low Value"]
VALUE_TYPE_PROBS = [0.5, 0.3, 0.2]
BRANDS = ["Luxe Atelier", "Maison Orion", "Aurora Jewels", "Velvet Crest", "Noble Timber"]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/East/Hangzhou",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed: int = 42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        now = pd.Timestamp.now().normalize()
        store_df = self._generate_stores(num_stores, now)
        warehouse_df = self._generate_warehouses(num_stores)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, now)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n, now):
        rng = self._rng
        store_keys = [f"SK{i + 1:05d}" for i in range(n)]
        store_ids = [f"S{i + 1:04d}" for i in range(n)]

        brands = [str(rng.choice(BRANDS)) for _ in range(n)]
        for i in range(1, n):
            if rng.random() < 0.1:
                brands[i] = None  # simulate missing brand names

        org_paths = [str(rng.choice(ORG_PATHS)) for _ in range(n)]

        domain_types = [str(rng.choice(ALL_PRIVATE_DOMAIN_TYPES)) for _ in range(n)]
        domain_types[0] = RELEVANT_PRIVATE_DOMAIN_TYPES[0]

        opening_days = rng.integers(180, 730, size=n)
        opening_dates = [now - pd.Timedelta(days=int(d)) for d in opening_days]

        value_types = [str(rng.choice(VALUE_TYPES, p=VALUE_TYPE_PROBS)) for _ in range(n)]
        value_types[0] = "High Value"

        return pd.DataFrame({
            "store_key": store_keys,
            "store_id": store_ids,
            "brand_name": brands,
            "org_path": org_paths,
            "private_domain_type": domain_types,
            "opening_date": pd.to_datetime(opening_dates),
            "a_value_type": value_types,
        })

    def _generate_warehouses(self, n):
        k = max(2, min(8, n))
        return pd.DataFrame({
            "biz_id": [f"BIZ{j + 1:03d}" for j in range(k)],
            "git_repo": [f"wh-repo-{j + 1:02d}" for j in range(k)],
        })

    def _generate_sales(self, store_df, warehouse_df, m, now):
        rng = self._rng
        if m == 0:
            return pd.DataFrame(columns=["trans_date", "store_key", "store_id", "amount", "biz_id"])

        n_store = len(store_df)
        idx = rng.integers(0, n_store, size=m)
        idx[0] = 0  # guarantee the first store has transactions

        openings = pd.DatetimeIndex(store_df["opening_date"].iloc[idx].to_numpy())
        span = np.maximum(np.asarray((now - openings).days, dtype=int), 1)
        offsets = np.floor(rng.random(m) * span).astype(int)
        dates = pd.Series(openings + pd.to_timedelta(offsets, unit="D")).dt.normalize()

        amounts = np.round(rng.uniform(500, 10000, size=m), 2)
        biz_ids = rng.choice(warehouse_df["biz_id"].to_numpy(), size=m)

        # Inject dirty records for cleansing: null amounts, non-positive amounts,
        # transactions before the store opening date, and exact duplicates.
        null_idx = rng.choice(m, size=int(m * 0.05), replace=False)
        amounts[null_idx] = np.nan
        neg_idx = rng.choice(m, size=int(m * 0.03), replace=False)
        amounts[neg_idx] = -np.abs(amounts[neg_idx])
        early_idx = rng.choice(m, size=int(m * 0.03), replace=False)
        for k in early_idx:
            dates.iloc[k] = dates.iloc[k] - pd.Timedelta(days=5)

        sales = pd.DataFrame({
            "trans_date": dates.to_numpy(),
            "store_key": store_df["store_key"].to_numpy()[idx],
            "store_id": store_df["store_id"].to_numpy()[idx],
            "amount": amounts,
            "biz_id": biz_ids,
        })

        dup_idx = rng.choice(m, size=int(m * 0.03), replace=False)
        sales = pd.concat([sales, sales.iloc[dup_idx]], ignore_index=True)
        sales = sales.iloc[rng.permutation(len(sales))].reset_index(drop=True)
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        return sales[["trans_date", "store_key", "store_id", "amount", "biz_id"]]
