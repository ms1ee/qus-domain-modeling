"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewels",
        "Noble Watch",
        "Velvet Cosmetics",
        "Crest Leather",
        "Orchid Couture",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai/Flagship",
        "HQ/North/Beijing/Mall",
        "HQ/South/Guangzhou/Plaza",
        "HQ/West/Chengdu/Center",
    ]
    PRIVATE_DOMAIN_TYPES = ["Enterprise WeChat", "Mini Program", "Community Group", "Offline Only"]
    RELEVANT_TYPES = ["Enterprise WeChat", "Mini Program", "Community Group"]
    HIGH_VALUE_LABEL = "High Value"
    OTHER_VALUE_LABELS = ["Normal Value", "Low Value"]
    DIRTY_RATIO = 0.03          # share of sales rows given dirty values
    HISTORY_DAYS = 730          # transaction history window (days back from today)
    MIN_OPENING_AGE_DAYS = 400  # stores opened at least this many days ago
    MAX_OPENING_AGE_DAYS = 2000

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        today = pd.Timestamp(datetime.now().date())
        warehouse_df = self._build_warehouses(num_stores)
        store_df = self._build_stores(num_stores, today)
        sales_df = self._build_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    def _build_warehouses(self, num_stores):
        count = max(2, min(num_stores, 8))
        biz_ids = [f"BG{i:03d}" for i in range(1, count + 1)]
        git_repos = [f"wh-repo-{i:02d}" for i in range(1, count + 1)]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": git_repos})

    def _build_stores(self, num_stores, today):
        records = []
        for i in range(num_stores):
            store_key = i + 1
            is_high = (i % 2 == 0)  # roughly half are high-value stores
            if is_high:
                pdt = str(self.rng.choice(self.RELEVANT_TYPES))
                a_value = self.HIGH_VALUE_LABEL
            else:
                pdt = str(self.rng.choice(self.PRIVATE_DOMAIN_TYPES))
                a_value = str(self.rng.choice(self.OTHER_VALUE_LABELS))
            brand = None if self.rng.random() < 0.10 else str(self.rng.choice(self.BRANDS))
            org_path = str(self.rng.choice(self.ORG_PATHS))
            age_days = int(self.rng.integers(self.MIN_OPENING_AGE_DAYS, self.MAX_OPENING_AGE_DAYS))
            opening = today - pd.Timedelta(days=age_days)
            records.append(
                {
                    "store_key": store_key,
                    "store_id": f"S{store_key:05d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": pdt,
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(records)

    def _build_sales(self, store_df, warehouse_df, num_sales, today):
        high_keys = store_df.loc[store_df["a_value_type"] == self.HIGH_VALUE_LABEL, "store_key"].tolist()
        all_keys = store_df["store_key"].tolist()
        open_map = dict(zip(store_df["store_key"], store_df["opening_date"]))
        biz_ids = warehouse_df["biz_id"].tolist()
        history_start = today - pd.Timedelta(days=self.HISTORY_DAYS)

        records = []
        for i in range(num_sales):
            if high_keys and self.rng.random() < 0.8:
                key = int(self.rng.choice(high_keys))
            else:
                key = int(self.rng.choice(all_keys))
            opening = open_map[key]
            lo = max(opening + pd.Timedelta(days=1), history_start)
            span = max(1, (today - lo).days)
            trans = lo + pd.Timedelta(days=int(self.rng.integers(0, span)))
            amount = round(float(self.rng.uniform(50, 5000)), 2)
            biz = str(self.rng.choice(biz_ids))
            records.append([trans, key, amount, biz])

        sales_df = pd.DataFrame(records, columns=["trans_date", "store_key", "amount", "biz_id"])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = sales_df["amount"].astype(float)

        # Inject dirty records for cleansing demonstration.
        k = int(num_sales * self.DIRTY_RATIO)
        if k > 0:
            chosen = self.rng.choice(num_sales, size=min(num_sales, 3 * k), replace=False)
            null_idx = chosen[:k]
            zero_idx = chosen[k:2 * k]
            early_idx = chosen[2 * k:3 * k]
            sales_df.loc[null_idx, "amount"] = np.nan
            sales_df.loc[zero_idx, "amount"] = 0.0
            for idx in early_idx:
                key = int(sales_df.at[idx, "store_key"])
                opening = open_map[key]
                back = int(self.rng.integers(1, 31))
                sales_df.at[idx, "trans_date"] = opening - pd.Timedelta(days=back)

            dup_idx = self.rng.choice(num_sales, size=k, replace=False)
            duplicates = sales_df.iloc[dup_idx].copy()
            sales_df = pd.concat([sales_df, duplicates], ignore_index=True)

        perm = self.rng.permutation(len(sales_df))
        sales_df = sales_df.iloc[perm].reset_index(drop=True)
        return sales_df[["trans_date", "store_key", "amount", "biz_id"]]
