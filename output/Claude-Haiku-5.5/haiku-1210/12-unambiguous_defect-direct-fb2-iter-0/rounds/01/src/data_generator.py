"""Simulated multi-source data generation for high-value store analytics."""

import numpy as np
import pandas as pd

PRIVATE_DOMAIN_TYPES = [
    "Member Community",
    "Mini Program Mall",
    "Live Streaming Room",
    "Franchise Partner",
    "Social Group",
]
RELEVANT_PRIVATE_DOMAIN_TYPES = [
    "Member Community",
    "Mini Program Mall",
    "Live Streaming Room",
]
BRAND_NAMES = ["Aurora", "Lumiere", "Velvet Oak", "Nova Atelier", "Ember & Co"]
REGIONS = ["North", "South", "East", "West"]
CITIES = ["Shanghai", "Shenzhen", "Hangzhou", "Chengdu", "Wuhan", "Nanjing"]
NUM_BUSINESS_GROUPS = 5
SALES_WINDOW_DAYS = 730


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0 or num_sales <= 0:
            raise ValueError("num_stores and num_sales must be positive integers")

        self.rng = np.random.default_rng(self.seed)
        now = pd.Timestamp.now().normalize()
        store_df = self._generate_store_dimension(num_stores, now)
        warehouse_df = self._generate_warehouse_info()
        sales_df = self._generate_sales_details(store_df, warehouse_df, num_sales, now)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Store dimension table
    # ------------------------------------------------------------------
    def _generate_store_dimension(self, n, now):
        rng = self.rng
        store_key = np.arange(1, n + 1)
        store_id = np.array([f"S{k:05d}" for k in store_key], dtype=object)

        brand = rng.choice(BRAND_NAMES, size=n).astype(object)
        brand[rng.random(n) < 0.1] = None  # missing brand names, filled during cleansing

        regions = rng.choice(REGIONS, size=n)
        cities = rng.choice(CITIES, size=n)
        org_path = np.array(
            [f"{r}/{c}/Store-{k:05d}" for r, c, k in zip(regions, cities, store_key)],
            dtype=object,
        )

        private_domain = rng.choice(PRIVATE_DOMAIN_TYPES, size=n).astype(object)
        a_value = np.where(rng.random(n) < 0.75, "High Value", "Standard Value").astype(object)

        opening_days = rng.integers(60, 900, size=n)

        # Guarantee at least one qualifying high-value store with an old opening date.
        brand[0] = BRAND_NAMES[0]
        private_domain[0] = RELEVANT_PRIVATE_DOMAIN_TYPES[0]
        a_value[0] = "High Value"
        opening_days[0] = 900

        opening_date = now - pd.to_timedelta(opening_days, unit="D")

        return pd.DataFrame(
            {
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_domain,
                "a_value_type": a_value,
                "opening_date": pd.to_datetime(opening_date),
            }
        )

    # ------------------------------------------------------------------
    # Warehouse information table
    # ------------------------------------------------------------------
    def _generate_warehouse_info(self):
        biz_ids = [f"BG{i:02d}" for i in range(1, NUM_BUSINESS_GROUPS + 1)]
        git_repos = [f"retail-ops/warehouse-{i:02d}" for i in range(1, NUM_BUSINESS_GROUPS + 1)]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": git_repos})

    # ------------------------------------------------------------------
    # Sales detail table
    # ------------------------------------------------------------------
    def _generate_sales_details(self, store_df, warehouse_df, num_sales, now):
        rng = self.rng
        n_st = len(store_df)

        # Every store receives at least one transaction when possible.
        base = min(n_st, num_sales)
        store_idx = np.concatenate(
            [np.arange(base), rng.integers(0, n_st, size=num_sales - base)]
        ).astype(int)

        store_key = store_df["store_key"].to_numpy()[store_idx]
        store_id = store_df["store_id"].to_numpy()[store_idx]

        offsets = rng.integers(0, SALES_WINDOW_DAYS, size=num_sales)
        dates = (now - pd.to_timedelta(offsets, unit="D")).normalize().to_numpy(copy=True)

        amount = np.round(rng.uniform(20, 3000, size=num_sales), 2).astype(float)
        biz_id = rng.choice(warehouse_df["biz_id"].to_numpy(), size=num_sales)

        # Inject dirty data: NULL amounts, non-positive amounts, dates before opening.
        r = rng.random(num_sales)
        amount[r < 0.03] = np.nan
        neg_mask = (r >= 0.03) & (r < 0.06)
        amount[neg_mask] = -np.abs(amount[neg_mask])
        zero_mask = (r >= 0.06) & (r < 0.07)
        amount[zero_mask] = 0.0

        opening_map = store_df.set_index("store_key")["opening_date"]
        openings = pd.to_datetime(opening_map.loc[store_key]).to_numpy()
        early_mask = rng.random(num_sales) < 0.03
        dates[early_mask] = openings[early_mask] - np.timedelta64(15, "D")

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(dates),
                "store_key": store_key,
                "store_id": store_id,
                "amount": amount,
                "biz_id": biz_id,
            }
        )

        # Inject duplicate records to exercise deduplication.
        n_dup = max(1, int(0.02 * num_sales))
        dup_idx = rng.integers(0, num_sales, size=n_dup)
        sales = pd.concat([sales, sales.iloc[dup_idx]], ignore_index=True)

        sales = sales.sample(frac=1, random_state=self.seed).reset_index(drop=True)
        return sales
