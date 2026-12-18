"""Simulated multi-source data generator for the high-value store analytics tool."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    SEED = 42
    BRANDS = [
        "Luxora",
        "Maison Aurel",
        "Verde & Co",
        "Noble Atelier",
        "Crest Jewels",
        "Aurum House",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai/Flagship",
        "HQ/East/Hangzhou/Mall",
        "HQ/North/Beijing/Central",
        "HQ/South/Shenzhen/Outlet",
        "HQ/West/Chengdu/Plaza",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "Membership App",
    ]
    VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
    VALUE_PROBS = [0.4, 0.35, 0.25]
    NUM_WAREHOUSES = 5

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

    def __init__(self):
        self.rng = np.random.default_rng(self.SEED)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)
        today = pd.Timestamp(datetime.now().date())

        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n, today):
        rng = self.rng
        value_types = [str(v) for v in rng.choice(self.VALUE_TYPES, size=n, p=self.VALUE_PROBS)]
        value_types[0] = "High Value"  # guarantee at least one high-value store

        rows = []
        for i in range(n):
            brand = None if rng.random() < 0.1 else str(rng.choice(self.BRANDS))
            opening = today - pd.Timedelta(days=int(rng.integers(365, 365 * 6)))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": str(rng.choice(self.ORG_PATHS)),
                    "private_domain_type": str(rng.choice(self.PRIVATE_DOMAIN_TYPES)),
                    "a_value_type": value_types[i],
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=self.STORE_COLUMNS)

    def _generate_warehouses(self):
        rows = []
        for i in range(self.NUM_WAREHOUSES):
            rows.append(
                {
                    "biz_id": f"BIZ{i + 1:03d}",
                    "git_repo": f"git-warehouse-{i + 1:02d}",
                }
            )
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, wh_df, n, today):
        rng = self.rng
        if n == 0 or store_df.empty or wh_df.empty:
            return pd.DataFrame(columns=self.SALES_COLUMNS)

        weights = np.where(store_df["a_value_type"] == "High Value", 3.0, 1.0)
        weights = weights / weights.sum()
        biz_ids = wh_df["biz_id"].tolist()

        rows = []
        for _ in range(n):
            # occasional duplicate of the previous record (for deduplication)
            if rows and rng.random() < 0.05:
                rows.append(dict(rows[-1]))
                continue

            s_idx = int(rng.choice(len(store_df), p=weights))
            store = store_df.iloc[s_idx]
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 1)
            trans_date = opening + pd.Timedelta(days=int(rng.integers(0, span)))

            # occasional transaction before the store opening date (outlier)
            if rng.random() < 0.05:
                trans_date = opening - pd.Timedelta(days=int(rng.integers(1, 60)))

            amount = round(float(rng.uniform(10, 2000)), 2)
            r = rng.random()
            if r < 0.03:
                amount = np.nan  # NULL amount
            elif r < 0.06:
                amount = -abs(amount)  # non-positive amount (outlier)

            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": str(rng.choice(biz_ids)),
                }
            )
        sales_df = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        sales_df["amount"] = sales_df["amount"].astype(float)
        return sales_df
