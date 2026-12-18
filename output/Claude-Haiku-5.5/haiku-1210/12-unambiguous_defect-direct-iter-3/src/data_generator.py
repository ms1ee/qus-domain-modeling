"""Simulated multi-source data generator for high-value retail store analytics."""
from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    PRIVATE_DOMAIN_TYPES = ["Franchise", "Direct Operated", "Partner", "Online"]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
    BRANDS = ["Brand Alpha", "Brand Beta", "Brand Gamma", "Brand Delta"]
    ORG_PATHS = [
        "East/Shanghai/Group1",
        "North/Beijing/Group2",
        "South/Shenzhen/Group3",
    ]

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

    DEFECT_RATIO = 0.03

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores=10, num_sales=100):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(int(num_stores), 0)
        num_sales = max(int(num_sales), 0)
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        today = pd.Timestamp(datetime.now().date())
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            days_back = int(self.rng.integers(365 * 2, 365 * 6))
            opening = today - pd.Timedelta(days=days_back)
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": f"S{store_key:05d}",
                    # Some brand names are NULL to exercise the cleansing step.
                    "brand_name": None if i % 5 == 4 else self.BRANDS[i % len(self.BRANDS)],
                    "org_path": self.ORG_PATHS[i % len(self.ORG_PATHS)],
                    "private_domain_type": self.PRIVATE_DOMAIN_TYPES[
                        i % len(self.PRIVATE_DOMAIN_TYPES)
                    ],
                    "a_value_type": "High Value" if i % 2 == 0 else "Normal Value",
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=self.STORE_COLUMNS)

    def _generate_sales(self, store_df, num_sales):
        if store_df.empty or num_sales <= 0:
            return pd.DataFrame(columns=self.SALES_COLUMNS)

        n_stores = len(store_df)
        store_idx = np.arange(num_sales) % n_stores
        store_keys = store_df["store_key"].to_numpy()[store_idx].astype(np.int64)
        open_days = (
            pd.to_datetime(store_df["opening_date"])
            .to_numpy()
            .astype("datetime64[D]")[store_idx]
        )
        today_day = np.datetime64(datetime.now().date(), "D")
        span = np.maximum((today_day - open_days).astype(int), 1)
        offsets = np.floor(self.rng.random(num_sales) * span).astype(int)
        trans = open_days + offsets.astype("timedelta64[D]")
        amounts = np.round(self.rng.uniform(100, 5000, num_sales), 2)
        biz = np.array(self.rng.choice(self.BIZ_IDS, size=num_sales), dtype=object)

        # Inject data-quality defects for the cleansing pipeline.
        k = int(num_sales * self.DEFECT_RATIO)
        if k > 0:
            perm = self.rng.permutation(num_sales)
            null_pos = perm[:k]
            neg_pos = perm[k:2 * k]
            early_pos = perm[2 * k:3 * k]
            dup_src = perm[3 * k:4 * k]
            dup_dst = perm[4 * k:5 * k]

            amounts[null_pos] = np.nan
            amounts[neg_pos] = -amounts[neg_pos]
            trans[early_pos] = open_days[early_pos] - np.timedelta64(30, "D")

            biz[dup_dst] = biz[dup_src]
            trans[dup_dst] = trans[dup_src]
            store_keys[dup_dst] = store_keys[dup_src]
            amounts[dup_dst] = amounts[dup_src]

        return pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans),
                "store_key": store_keys,
                "amount": amounts,
                "biz_id": biz,
            },
            columns=self.SALES_COLUMNS,
        )

    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": self.BIZ_IDS,
                "git_repo": [
                    f"git.retail-ops.example.com/warehouse/{biz.lower()}"
                    for biz in self.BIZ_IDS
                ],
            },
            columns=self.WAREHOUSE_COLUMNS,
        )
