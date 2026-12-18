"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxe Watch",
    "Aurora Jewelry",
    "Velvet Handbags",
    "Maison Silk",
    "Crystal Atelier",
]
PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Mobile App",
    "Official Account",
    "Enterprise WeCom",
]
REGIONS = ["East", "South", "North", "West"]
NON_HIGH_VALUE_TYPES = ["Normal Value", "Low Value"]

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=None):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        self.rng = np.random.default_rng(self.seed)
        today = pd.Timestamp.now().normalize()

        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses(max(3, min(num_stores, 8)))
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            opening = today - pd.Timedelta(days=int(self.rng.integers(365, 365 * 5)))
            brand = None if self.rng.random() < 0.1 else str(self.rng.choice(BRAND_NAMES))
            if i == 0 or self.rng.random() < 0.4:
                value_type = "High Value"
            else:
                value_type = str(self.rng.choice(NON_HIGH_VALUE_TYPES))
            region = str(self.rng.choice(REGIONS))
            city = int(self.rng.integers(1, 6))
            mall = int(self.rng.integers(1, 10))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"ST{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": f"{region}/City{city:02d}/Mall{mall:02d}",
                    "private_domain_type": str(self.rng.choice(PRIVATE_DOMAIN_TYPES)),
                    "opening_date": opening,
                    "a_value_type": value_type,
                }
            )
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self, num_biz):
        rows = [
            {"biz_id": f"BIZ{j + 1:03d}", "git_repo": f"WH-{j + 1:03d}"}
            for j in range(num_biz)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        biz_ids = warehouse_df["biz_id"].tolist()
        stores = store_df.to_dict("records")
        num_store_rows = len(stores)
        rows = []
        for k in range(num_sales):
            if k < num_store_rows:
                idx = k  # guarantee every store gets at least one transaction
            else:
                idx = int(self.rng.integers(num_store_rows))
            store = stores[idx]
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 1)
            if self.rng.random() < 0.03:
                # simulated dirty record: transaction before store opening
                trans = opening - pd.Timedelta(days=int(self.rng.integers(1, 90)))
            else:
                trans = opening + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            amount = round(float(self.rng.lognormal(mean=7.6, sigma=0.7)), 2)
            r = self.rng.random()
            if r < 0.02:
                amount = None  # simulated NULL amount
            elif r < 0.04:
                amount = -amount  # simulated non-positive amount
            rows.append(
                {
                    "trans_date": trans,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": str(self.rng.choice(biz_ids)),
                }
            )

        # simulated duplicated records
        num_dup = int(num_sales * 0.02)
        for _ in range(num_dup):
            j = int(self.rng.integers(len(rows)))
            rows.append(dict(rows[j]))

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
