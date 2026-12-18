"""Generates simulated store, sales and warehouse tables as pandas DataFrames."""

import numpy as np
import pandas as pd

import config


class DataGenerator:
    BRANDS = ["Luxora", "Maison Velle", "Aurum House", "Crest & Co", "Noble Thread", "Serene Lab"]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    DOMAIN_PROBS = [0.45, 0.35, 0.20]
    OTHER_VALUE_TYPES = ["Standard Value", "Low Value"]
    NUM_WAREHOUSES = 5

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp.now().normalize()
        warehouse_df = self._generate_warehouses()
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, num_sales, today, warehouse_df)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ helpers
    def _pick(self, options, probs=None):
        idx = int(self.rng.choice(len(options), p=probs))
        return options[idx]

    def _generate_warehouses(self):
        biz_ids = [f"BIZ{i + 1:03d}" for i in range(self.NUM_WAREHOUSES)]
        git_repos = [f"wh-{i + 1:03d}-retail" for i in range(self.NUM_WAREHOUSES)]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": git_repos})

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one qualifying high-value store.
                a_value_type = config.HIGH_VALUE_TYPE
                domain = "Headquarters Direct"
            else:
                if self.rng.random() < 0.75:
                    a_value_type = config.HIGH_VALUE_TYPE
                else:
                    a_value_type = self._pick(self.OTHER_VALUE_TYPES)
                domain = self._pick(self.DOMAIN_TYPES, self.DOMAIN_PROBS)

            brand = self._pick(self.BRANDS)
            if self.rng.random() < 0.08:
                brand = None  # simulated missing brand name

            opening = today - pd.Timedelta(days=int(self.rng.integers(400, 1500)))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self._pick(self.ORG_PATHS),
                    "private_domain_type": domain,
                    "a_value_type": a_value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(rows)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_sales(self, store_df, num_sales, today, warehouse_df):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        n = num_sales
        num_stores = len(store_df)
        store_idx = self.rng.integers(0, num_stores, size=n)
        offsets = self.rng.integers(0, 365, size=n).astype("timedelta64[D]")
        opens = store_df["opening_date"].to_numpy()[store_idx]
        trans = today.to_datetime64() - offsets
        trans = np.maximum(trans, opens)

        amounts = np.round(self.rng.uniform(50, 5000, size=n), 2).astype(float)
        store_keys = store_df["store_key"].to_numpy()[store_idx]
        biz_values = warehouse_df["biz_id"].to_numpy()
        biz = biz_values[self.rng.integers(0, len(biz_values), size=n)]

        # Inject abnormal records for cleansing: nulls, non-positive amounts,
        # and transactions dated before the store opening date.
        r = self.rng.random(n)
        null_mask = r < 0.03
        neg_mask = (r >= 0.03) & (r < 0.05)
        early_mask = (r >= 0.05) & (r < 0.07)
        amounts[null_mask] = np.nan
        amounts[neg_mask] = -amounts[neg_mask]
        early_days = self.rng.integers(1, 30, size=n).astype("timedelta64[D]")
        early = opens - early_days
        trans = np.where(early_mask, early, trans)

        sales = pd.DataFrame(
            {
                "trans_date": trans,
                "store_key": store_keys,
                "amount": amounts,
                "biz_id": biz,
            }
        )
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])

        # Inject exact duplicate rows (about 3%) for deduplication.
        k = int(round(n * 0.03))
        if k > 0:
            dup_idx = self.rng.integers(0, n, size=k)
            sales = pd.concat([sales, sales.iloc[dup_idx]], ignore_index=True)

        return sales[columns].reset_index(drop=True)
