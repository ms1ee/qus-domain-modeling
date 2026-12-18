"""Simulated data generator for high-value retail brand store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = ["Brand Alpha", "Brand Beta", "Brand Gamma", "Brand Delta"]
PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Community Group", "Video Channel"]
VALUE_TYPES_NON_HIGH = ["Medium Value", "Low Value"]
REGIONS = ["North", "South", "East", "West"]
BIZ_IDS = ["BG01", "BG02", "BG03", "BG04"]
WAREHOUSE_CODES = ["wh-north-01", "wh-south-01", "wh-east-01", "wh-west-01"]

STORE_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path",
    "private_domain_type", "a_value_type", "opening_date",
]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores=10, num_sales=100):
        """Return (store_df, sales_df, warehouse_df)."""
        store_df = self._generate_stores(int(num_stores))
        sales_df = self._generate_sales(store_df, int(num_sales))
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        today = pd.Timestamp(datetime.now().date())
        rows = []
        for i in range(num_stores):
            key = i + 1
            if i % 4 == 3:
                brand = None  # simulate missing brand information
            else:
                brand = BRANDS[int(self.rng.integers(len(BRANDS)))]
            org_path = (
                f"{REGIONS[i % len(REGIONS)]}/City{int(self.rng.integers(1, 6))}"
                f"/District{int(self.rng.integers(1, 4))}"
            )
            if i == 0:
                private_type = "Mini Program"
            else:
                private_type = PRIVATE_DOMAIN_TYPES[int(self.rng.integers(len(PRIVATE_DOMAIN_TYPES)))]
            if i % 2 == 0:
                value_type = "High Value"
            else:
                value_type = str(self.rng.choice(VALUE_TYPES_NON_HIGH))
            opening = today - pd.Timedelta(days=int(self.rng.integers(365, 1500)))
            rows.append({
                "store_key": key,
                "store_id": f"ST{key:05d}",
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_type,
                "a_value_type": value_type,
                "opening_date": opening,
            })
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_sales(self, store_df, num_sales):
        today = pd.Timestamp(datetime.now().date())
        records = []
        if len(store_df) > 0 and num_sales > 0:
            for _ in range(num_sales):
                srow = store_df.iloc[int(self.rng.integers(len(store_df)))]
                opening = pd.Timestamp(srow["opening_date"])
                span = max((today - opening).days, 1)
                if self.rng.random() < 0.05:
                    offset = -int(self.rng.integers(1, 30))  # before opening date (outlier)
                else:
                    offset = int(self.rng.integers(0, span))
                trans_date = opening + pd.Timedelta(days=offset)

                r = self.rng.random()
                if r < 0.05:
                    amount = np.nan  # NULL amount
                elif r < 0.10:
                    amount = float(-round(self.rng.uniform(0, 100), 2))  # non-positive (outlier)
                else:
                    amount = float(round(self.rng.uniform(50, 2000), 2))

                biz_id = BIZ_IDS[int(self.rng.integers(len(BIZ_IDS)))]
                records.append({
                    "trans_date": trans_date,
                    "store_key": int(srow["store_key"]),
                    "amount": amount,
                    "biz_id": biz_id,
                })

            # Inject duplicates by overwriting some rows with copies (keeps total = num_sales)
            n_dup = num_sales // 20
            if num_sales >= 2 * n_dup + 1:
                for k in range(n_dup):
                    records[num_sales - 1 - k] = dict(records[k])

            order = self.rng.permutation(len(records))
            records = [records[int(i)] for i in order]

        sales_df = pd.DataFrame(records, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df.reset_index(drop=True)

    def _generate_warehouses(self):
        return pd.DataFrame({"biz_id": BIZ_IDS, "git_repo": WAREHOUSE_CODES}, columns=WAREHOUSE_COLUMNS)
