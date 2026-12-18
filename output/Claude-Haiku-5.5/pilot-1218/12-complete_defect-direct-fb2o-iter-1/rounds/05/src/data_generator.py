"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewels",
        "Velvet Timepiece",
        "Maison Noir",
        "Crystal Lane",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = ["WeCom", "Mini Program", "Official Account", "Membership App"]
    NON_HIGH_VALUE_TYPES = ["Normal Value", "Low Value"]
    BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]
    WINDOW_DAYS = 1095  # sales window: roughly the last three years

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0 or num_sales <= 0:
            raise ValueError("num_stores and num_sales must be positive integers")

        today = pd.Timestamp.now().normalize()
        window_start = today - pd.Timedelta(days=self.WINDOW_DAYS)

        store_df = self._generate_stores(num_stores, window_start)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales, window_start)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, n, window_start):
        store_keys = np.arange(1, n + 1)
        store_ids = [f"S{k:05d}" for k in store_keys]

        brands = [self.BRANDS[i % len(self.BRANDS)] for i in range(n)]
        for i in range(n):
            if i % 4 == 3:  # some brand names are missing on purpose
                brands[i] = None

        org_paths = self.rng.choice(self.ORG_PATHS, size=n).tolist()
        domain_types = self.rng.choice(self.PRIVATE_DOMAIN_TYPES, size=n).tolist()

        value_types = []
        for i in range(n):
            if i % 2 == 0:
                value_types.append("High Value")
            else:
                value_types.append(str(self.rng.choice(self.NON_HIGH_VALUE_TYPES)))

        offsets = self.rng.integers(self.WINDOW_DAYS + 60, self.WINDOW_DAYS + 700, size=n)
        opening_dates = [window_start - pd.Timedelta(days=int(d)) for d in offsets]

        return pd.DataFrame(
            {
                "store_key": store_keys,
                "store_id": store_ids,
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": domain_types,
                "a_value_type": value_types,
                "opening_date": pd.to_datetime(opening_dates),
            }
        )

    # -------------------------------------------------------------- warehouses
    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": list(self.BIZ_IDS),
                "git_repo": [f"https://git.local/warehouse/{b.lower()}" for b in self.BIZ_IDS],
            }
        )

    # ------------------------------------------------------------------- sales
    def _generate_sales(self, store_df, n, window_start):
        num_stores = len(store_df)
        store_pos = np.arange(n) % num_stores  # every store receives transactions
        self.rng.shuffle(store_pos)

        store_keys = store_df["store_key"].to_numpy()[store_pos]
        store_ids = store_df["store_id"].to_numpy()[store_pos]

        days = self.rng.integers(0, self.WINDOW_DAYS, size=n)
        trans_dates = window_start + pd.to_timedelta(days, unit="D")
        amounts = np.round(self.rng.uniform(50, 5000, size=n), 2)
        biz_ids = self.rng.choice(self.BIZ_IDS, size=n)

        sales = pd.DataFrame(
            {
                "trans_date": pd.DatetimeIndex(trans_dates),
                "store_key": store_keys,
                "store_id": store_ids,
                "amount": amounts,
                "biz_id": biz_ids,
            }
        )

        # Dirty data: NULL amounts
        idx = self.rng.choice(n, size=max(1, int(n * 0.02)), replace=False)
        sales.loc[idx, "amount"] = np.nan

        # Dirty data: non-positive amounts
        idx = self.rng.choice(n, size=max(1, int(n * 0.02)), replace=False)
        sales.loc[idx, "amount"] = -sales.loc[idx, "amount"].abs()

        # Dirty data: transactions before the store opening date
        idx = self.rng.choice(n, size=max(1, int(n * 0.02)), replace=False)
        open_map = store_df.set_index("store_key")["opening_date"]
        before_open = pd.to_datetime(sales.loc[idx, "store_key"].map(open_map)) - pd.Timedelta(days=5)
        sales.loc[idx, "trans_date"] = before_open.to_numpy()

        # Dirty data: duplicated records
        dup_n = max(1, int(n * 0.03))
        duplicates = sales.sample(n=dup_n, random_state=int(self.rng.integers(0, 10**9)))
        sales = pd.concat([sales, duplicates], ignore_index=True)

        return sales[["trans_date", "store_key", "store_id", "amount", "biz_id"]]
