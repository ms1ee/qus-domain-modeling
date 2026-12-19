"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewelry",
        "Maison Verde",
        "Noble Timepiece",
        "Silk Harbor",
        "Crest Leather",
    ]
    ORG_PATHS = [
        "East China/Shanghai/Region-A",
        "East China/Hangzhou/Region-B",
        "North China/Beijing/Region-C",
        "South China/Shenzhen/Region-D",
        "West China/Chengdu/Region-E",
    ]
    PRIVATE_DOMAIN_TYPES = ["WeCom", "Mini Program", "Official Account", "App"]
    OTHER_VALUE_TYPES = ["Normal Value", "Low Value"]
    BIZ_COUNT = 5

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        store_df = self._generate_store_table(num_stores)
        warehouse_df = self._generate_warehouse_table()
        sales_df = self._generate_sales_table(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _generate_store_table(self, n):
        today = pd.Timestamp(datetime.now().date())
        store_key = np.arange(1, n + 1)
        store_id = [f"S{k:05d}" for k in store_key]

        brand_idx = self.rng.integers(0, len(self.BRANDS), n)
        brand_name = np.array(self.BRANDS, dtype=object)[brand_idx].astype(object)
        missing = self.rng.random(n) < 0.1
        brand_name[missing] = None

        org_idx = self.rng.integers(0, len(self.ORG_PATHS), n)
        org_path = [self.ORG_PATHS[i] for i in org_idx]

        pd_idx = self.rng.integers(0, len(self.PRIVATE_DOMAIN_TYPES), n)
        private_domain_type = [self.PRIVATE_DOMAIN_TYPES[i] for i in pd_idx]

        value_type = []
        for i in range(n):
            if i % 2 == 0:
                value_type.append("High Value")
            else:
                j = int(self.rng.integers(0, len(self.OTHER_VALUE_TYPES)))
                value_type.append(self.OTHER_VALUE_TYPES[j])

        days_back = self.rng.integers(365, 365 * 5, n)
        opening = (today - pd.to_timedelta(days_back, unit="D")).to_numpy()

        return pd.DataFrame(
            {
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand_name,
                "org_path": org_path,
                "private_domain_type": private_domain_type,
                "a_value_type": value_type,
                "opening_date": pd.to_datetime(opening),
            }
        )

    def _generate_warehouse_table(self):
        biz_ids = [f"BIZ{i:03d}" for i in range(1, self.BIZ_COUNT + 1)]
        git_repos = [f"WH-{i:03d}" for i in range(1, self.BIZ_COUNT + 1)]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": git_repos})

    def _generate_sales_table(self, store_df, warehouse_df, n_sales):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if n_sales == 0:
            return pd.DataFrame(columns=columns)

        today = np.datetime64(datetime.now().date(), "D")
        store_pos = self.rng.integers(0, len(store_df), n_sales)
        opening = store_df["opening_date"].to_numpy().astype("datetime64[D]")[store_pos]
        biz = warehouse_df["biz_id"].to_numpy()[
            self.rng.integers(0, len(warehouse_df), n_sales)
        ]

        earliest = today - np.timedelta64(730, "D")
        start = np.maximum(opening, earliest)
        span = (today - start).astype(int)
        offset = np.floor(self.rng.random(n_sales) * (span + 1)).astype(int)
        trans = start + offset.astype("timedelta64[D]")

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans),
                "store_key": store_df["store_key"].to_numpy()[store_pos],
                "amount": np.round(self.rng.uniform(50, 3000, n_sales), 2),
                "biz_id": biz,
            }
        ).reset_index(drop=True)

        # Inject dirty records so cleansing logic is exercised.
        k = n_sales // 20
        if k > 0:
            idx = self.rng.permutation(n_sales)[: 3 * k]
            null_idx = idx[:k]
            neg_idx = idx[k : 2 * k]
            early_idx = idx[2 * k : 3 * k]

            sales.loc[null_idx, "amount"] = np.nan
            sales.loc[neg_idx, "amount"] = -np.round(self.rng.uniform(0, 100, k), 2)

            early_dates = pd.to_datetime(opening[early_idx]) - pd.to_timedelta(
                self.rng.integers(1, 31, k), unit="D"
            )
            sales.loc[early_idx, "trans_date"] = early_dates.to_numpy()

            dup_idx = self.rng.integers(0, n_sales, k)
            duplicates = sales.iloc[dup_idx]
            sales = pd.concat([sales, duplicates], ignore_index=True)

        sales = sales.iloc[self.rng.permutation(len(sales))].reset_index(drop=True)
        return sales[columns]
