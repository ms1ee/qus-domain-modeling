"""Simulated multi-source data generator for high-value store analytics."""
from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewels",
        "Maison Verre",
        "Noble Timepiece",
        "Crimson Couture",
    ]
    REGIONS = ["North China", "East China", "South China", "West China"]
    PRIVATE_DOMAIN_TYPES = [
        "WeChat Group",
        "Mini Program",
        "Official Account",
        "App Member",
    ]
    OTHER_VALUE_TYPES = ["Normal Value", "Low Value"]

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
        self._rng = np.random.default_rng()

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be a non-negative integer")

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses(num_stores)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        today = pd.Timestamp(datetime.now().date())
        rows = []
        for i in range(num_stores):
            store_id = f"S{i + 1:04d}"
            store_key = f"SK{i + 1:05d}"
            brand = None if self._rng.random() < 0.1 else str(self._rng.choice(self.BRANDS))
            region = str(self._rng.choice(self.REGIONS))
            city = f"City{int(self._rng.integers(1, 9))}"
            org_path = f"{region}/{city}/{store_id}"
            private_domain = str(self._rng.choice(self.PRIVATE_DOMAIN_TYPES))
            # Guarantee at least one high-value store.
            if i == 0 or self._rng.random() < 0.5:
                value_type = "High Value"
            else:
                value_type = str(self._rng.choice(self.OTHER_VALUE_TYPES))
            opening = today - pd.Timedelta(days=int(self._rng.integers(730, 1461)))
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self, num_stores):
        count = max(3, num_stores // 2 + 1)
        rows = [
            {"biz_id": f"BIZ{j + 1:03d}", "git_repo": f"wh-repo-{j + 1:03d}"}
            for j in range(count)
        ]
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        today = pd.Timestamp(datetime.now().date())
        biz_ids = warehouse_df["biz_id"].tolist()
        num_store_rows = len(store_df)
        rows = []
        for i in range(num_sales):
            # Every store receives at least one transaction when possible.
            idx = i if i < num_store_rows else int(self._rng.integers(0, num_store_rows))
            store = store_df.iloc[idx]
            opening = pd.Timestamp(store["opening_date"])
            span = max(1, (today - opening).days)

            # The first transaction of each store is always clean so that every
            # store (in particular every high-value store) has valid records.
            is_clean_seed = i < num_store_rows

            if not is_clean_seed and self._rng.random() < 0.03:
                # Dirty record: transaction earlier than store opening.
                trans_date = opening - pd.Timedelta(days=int(self._rng.integers(1, 60)))
            else:
                trans_date = today - pd.Timedelta(days=int(self._rng.integers(0, span)))

            amount = round(float(self._rng.uniform(50, 5000)), 2)
            roll = self._rng.random()
            if is_clean_seed:
                pass
            elif roll < 0.03:
                amount = np.nan  # dirty: missing amount
            elif roll < 0.06:
                amount = -amount  # dirty: non-positive amount

            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": str(self._rng.choice(biz_ids)),
                }
            )

        # Inject a few exact duplicates to exercise deduplication, by overwriting
        # trailing rows so that the total row count stays equal to num_sales.
        if len(rows) > num_store_rows + 3:
            for k in range(3):
                rows[len(rows) - 1 - k] = dict(rows[k])

        df = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce").astype(float)
        return df
