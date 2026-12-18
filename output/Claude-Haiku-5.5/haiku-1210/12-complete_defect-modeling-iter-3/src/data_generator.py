"""Simulated multi-source data generation for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Maison Verre",
    "Noble Timepiece",
    "Velvet Cosmetics",
    None,
    "",
]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/East/Hangzhou",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]
PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "Membership App",
]
OTHER_VALUE_TYPES = ["Normal Value", "Standard Value"]
BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]
WAREHOUSE_CODES = ["WH-SH-01", "WH-BJ-02", "WH-GZ-03", "WH-SZ-04", "WH-CD-05"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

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

    def __init__(self, seed=42):
        self.seed = seed
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        now = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, now)
        sales_df = self._generate_sales(store_df, num_sales, now)
        warehouse_df = self._generate_warehouse()
        return store_df, sales_df, warehouse_df

    def _pick(self, seq):
        return seq[int(self._rng.integers(0, len(seq)))]

    def _generate_stores(self, num_stores, now):
        rows = []
        for i in range(num_stores):
            if i == 0:
                value_type = "High Value"  # guarantee at least one high-value store
            elif self._rng.random() < 0.6:
                value_type = "High Value"
            else:
                value_type = self._pick(OTHER_VALUE_TYPES)
            opening = now - pd.Timedelta(days=int(self._rng.integers(365, 365 * 3)))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": self._pick(BRAND_NAMES),
                    "org_path": self._pick(ORG_PATHS),
                    "private_domain_type": self._pick(PRIVATE_DOMAIN_TYPES),
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        df["brand_name"] = df["brand_name"].astype(object)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_sales(self, store_df, num_sales, now):
        high_idx = [i for i, v in enumerate(store_df["a_value_type"]) if v == "High Value"]
        all_idx = list(range(len(store_df)))
        records = []
        for i in range(num_sales):
            if i < len(high_idx):
                s = high_idx[i]
            elif high_idx and self._rng.random() < 0.7:
                s = self._pick(high_idx)
            else:
                s = self._pick(all_idx)
            store = store_df.iloc[s]
            opening = pd.Timestamp(store["opening_date"])
            span = max(1, (now - opening).days)
            trans = opening + pd.Timedelta(days=int(self._rng.integers(0, span)))
            if self._rng.random() < 0.03:
                # simulated outlier: transaction before store opening
                trans = opening - pd.Timedelta(days=int(self._rng.integers(1, 30)))
            amount = round(float(self._rng.uniform(50, 2000)), 2)
            r = self._rng.random()
            if r < 0.03:
                amount = -amount  # negative outlier
            elif r < 0.05:
                amount = 0.0  # zero outlier
            elif r < 0.08:
                amount = np.nan  # NULL amount
            records.append(
                {
                    "trans_date": trans,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": self._pick(BIZ_IDS),
                }
            )
        df = pd.DataFrame(records, columns=self.SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = df["amount"].astype(float)
        if not df.empty:
            dup_n = max(1, int(len(df) * 0.03))
            dups = df.sample(n=dup_n, random_state=self.seed)
            df = pd.concat([df, dups], ignore_index=True)
            df = df.sample(frac=1, random_state=self.seed).reset_index(drop=True)
        return df

    def _generate_warehouse(self):
        return pd.DataFrame(
            {"biz_id": BIZ_IDS, "git_repo": WAREHOUSE_CODES},
            columns=self.WAREHOUSE_COLUMNS,
        )
