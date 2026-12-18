"""Simulated multi-source data generation for high-value store analytics."""

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    SEED = 20240601
    BRANDS = ["Luxe Atelier", "Maison Verde", "Aurora Jewelry", "Velvet Timepiece", "Noble Leather"]
    ORG_PATHS = [
        "East/Shanghai/Region-01",
        "East/Hangzhou/Region-02",
        "South/Shenzhen/Region-03",
        "North/Beijing/Region-04",
        "West/Chengdu/Region-05",
    ]
    PRIVATE_DOMAIN_TYPES = ["WeCom", "Mini Program", "Official Account", "App"]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]

    def __init__(self):
        self._rng = np.random.default_rng(self.SEED)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n):
        today = pd.Timestamp.now().normalize()
        keys = np.arange(1, n + 1, dtype="int64")
        store_ids = [f"S{k:05d}" for k in keys]

        brands = []
        for i in range(n):
            if i % 7 == 3:
                brands.append(None)  # simulated missing brand name
            else:
                brands.append(self.BRANDS[i % len(self.BRANDS)])

        org_paths = [self.ORG_PATHS[int(self._rng.integers(0, len(self.ORG_PATHS)))] for _ in range(n)]
        domain_types = [
            self.PRIVATE_DOMAIN_TYPES[int(self._rng.integers(0, len(self.PRIVATE_DOMAIN_TYPES)))]
            for _ in range(n)
        ]
        days_back = self._rng.integers(180, 900, size=n)
        openings = [today - pd.Timedelta(days=int(d)) for d in days_back]
        value_types = ["High Value" if i % 2 == 0 else "Normal Value" for i in range(n)]

        return pd.DataFrame(
            {
                "store_key": keys,
                "store_id": store_ids,
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": domain_types,
                "opening_date": pd.to_datetime(openings),
                "a_value_type": value_types,
            }
        )

    def _generate_warehouses(self):
        codes = [f"WH-{i + 1:03d}" for i in range(len(self.BIZ_IDS))]
        return pd.DataFrame({"biz_id": list(self.BIZ_IDS), "git_repo": codes})

    def _generate_sales(self, store_df, num_sales):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        today64 = pd.Timestamp.now().normalize().to_datetime64()
        n_stores = len(store_df)
        # Round-robin assignment guarantees every store receives transactions.
        idx = np.arange(num_sales) % n_stores
        store_keys = store_df["store_key"].to_numpy()[idx]
        opens = store_df["opening_date"].to_numpy()[idx].astype("datetime64[ns]")

        span_days = (today64 - opens).astype("timedelta64[D]").astype("int64")
        offset = np.floor(self._rng.random(num_sales) * (span_days + 1)).astype("int64")
        trans = opens + offset.astype("timedelta64[D]")

        amounts = np.round(self._rng.uniform(20.0, 2000.0, num_sales), 2)
        biz = self._rng.choice(self.BIZ_IDS, size=num_sales)

        # Inject dirty records (missing amount, non-positive amount, pre-opening date).
        perm = self._rng.permutation(num_sales)
        k = num_sales // 20
        if k > 0:
            nan_idx = perm[:k]
            neg_idx = perm[k:2 * k]
            early_idx = perm[2 * k:3 * k]
            amounts = amounts.astype(float)
            amounts[nan_idx] = np.nan
            amounts[neg_idx] = -amounts[neg_idx]
            trans[early_idx] = opens[early_idx] - np.timedelta64(30, "D")

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans),
                "store_key": store_keys.astype("int64"),
                "amount": amounts.astype(float),
                "biz_id": biz,
            }
        )

        # Inject duplicate records to exercise deduplication.
        dup_count = num_sales // 25
        if dup_count > 0:
            sales = pd.concat([sales, sales.iloc[:dup_count].copy()], ignore_index=True)
        return sales.reset_index(drop=True)
