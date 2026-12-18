"""Simulated multi-source data generator for high-value store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

PRIVATE_DOMAIN_TYPES = [
    "Private Domain Mini Program",
    "Enterprise WeChat Group",
    "Community Membership",
    "Offline Membership",
]
BRANDS = [
    "Lumina Beauty",
    "Aurora Jewelry",
    "Velvet Watch Co",
    "Noble Leather",
    "Crystal Home",
]
ORG_REGIONS = [
    ("East China", "Shanghai"),
    ("North China", "Beijing"),
    ("South China", "Shenzhen"),
    ("West China", "Chengdu"),
]
BIZ_WAREHOUSES = {
    "BIZ001": "wh-east-01",
    "BIZ002": "wh-north-02",
    "BIZ003": "wh-south-03",
    "BIZ004": "wh-west-04",
    "BIZ005": "wh-central-05",
}
OTHER_VALUE_TYPES = ["Standard", "Low Value"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self):
        self.rng = np.random.default_rng()

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")
        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_store_dimension(num_stores, today)
        sales_df = self._generate_sales_detail(num_sales, store_df, today)
        warehouse_df = self._generate_warehouse_info()
        return store_df, sales_df, warehouse_df

    def _generate_store_dimension(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            store_id = f"S{store_key:04d}"
            # Some brand names are intentionally missing to exercise cleansing.
            brand_name = BRANDS[i % len(BRANDS)] if i % 7 != 6 else None
            region, city = ORG_REGIONS[i % len(ORG_REGIONS)]
            org_path = f"HQ/{region}/{city}/{store_id}"
            private_domain_type = PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)]
            if i % 2 == 0:
                a_value_type = "High Value"
            else:
                a_value_type = str(self.rng.choice(OTHER_VALUE_TYPES))
            opening_date = today - pd.Timedelta(days=int(self.rng.integers(365, 731)))
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand_name,
                    "org_path": org_path,
                    "private_domain_type": private_domain_type,
                    "opening_date": opening_date,
                    "a_value_type": a_value_type,
                }
            )
        return pd.DataFrame(
            rows,
            columns=[
                "store_key",
                "store_id",
                "brand_name",
                "org_path",
                "private_domain_type",
                "opening_date",
                "a_value_type",
            ],
        )

    def _generate_sales_detail(self, num_sales, store_df, today):
        n = num_sales
        store_pos = self.rng.integers(0, len(store_df), size=n)
        openings = pd.to_datetime(store_df["opening_date"]).reset_index(drop=True)
        open_arr = openings.iloc[store_pos].reset_index(drop=True)
        span = (today - open_arr).dt.days.clip(lower=0).to_numpy()
        offset = np.floor(self.rng.random(n) * (span + 1)).astype(int)
        trans_date = (open_arr + pd.to_timedelta(offset, unit="D")).dt.normalize()

        amount = np.round(self.rng.uniform(20, 5000, size=n), 2)
        biz_keys = np.array(list(BIZ_WAREHOUSES.keys()))
        biz_id = biz_keys[self.rng.integers(0, len(biz_keys), size=n)]

        df = pd.DataFrame(
            {
                "trans_date": trans_date.to_numpy(),
                "store_key": store_df["store_key"].to_numpy()[store_pos],
                "store_id": store_df["store_id"].to_numpy()[store_pos],
                "amount": amount,
                "biz_id": biz_id,
            }
        )

        # Inject data quality issues: NULL amounts, non-positive amounts,
        # transactions before the store opening date, and duplicate records.
        perm = self.rng.permutation(n)
        chunk = max(1, n // 20)
        null_idx = perm[:chunk]
        nonpos_idx = perm[chunk:2 * chunk]
        early_idx = perm[2 * chunk:3 * chunk]

        df.loc[null_idx, "amount"] = np.nan
        if len(nonpos_idx) > 0:
            df.loc[nonpos_idx, "amount"] = -np.round(
                self.rng.uniform(0, 100, size=len(nonpos_idx)), 2
            )
        if len(early_idx) > 0:
            open_map = dict(
                zip(store_df["store_key"], pd.to_datetime(store_df["opening_date"]))
            )
            days_before = self.rng.integers(1, 30, size=len(early_idx))
            early_dates = [
                open_map[int(k)] - pd.Timedelta(days=int(d))
                for k, d in zip(df.loc[early_idx, "store_key"], days_before)
            ]
            df.loc[early_idx, "trans_date"] = pd.to_datetime(early_dates)

        dup_src = self.rng.choice(n, size=max(1, n // 25), replace=False)
        dups = df.iloc[dup_src].copy()
        df = pd.concat([df, dups], ignore_index=True)
        df = df.iloc[self.rng.permutation(len(df))].reset_index(drop=True)
        return df

    def _generate_warehouse_info(self):
        return pd.DataFrame(
            {
                "biz_id": list(BIZ_WAREHOUSES.keys()),
                "git_repo": list(BIZ_WAREHOUSES.values()),
            }
        )
