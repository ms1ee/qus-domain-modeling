"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from datetime import datetime

import pandas as pd

A_VALUE_TYPES = ["High", "Medium", "Low"]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
BRANDS = [
    "Luxe Atelier",
    "Maison Aurora",
    "Crystal Bloom",
    "Velvet Oak",
    "Northern Pearl",
]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/East/Hangzhou",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed
        self._py_rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames.

        store_df columns: store_key, store_id, brand_name, org_path,
            private_domain_type, a_value_type, opening_date
        sales_df columns: trans_date, store_key, store_id, amount, biz_id
        warehouse_df columns: biz_id, git_repo
        """
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        today = pd.Timestamp(datetime.now().date())

        # Warehouse information table
        num_biz = max(2, min(num_stores, 5))
        biz_ids = [f"BIZ{i + 1:03d}" for i in range(num_biz)]
        warehouse_df = pd.DataFrame(
            {
                "biz_id": biz_ids,
                "git_repo": [f"wh-{i + 1:02d}" for i in range(num_biz)],
            }
        )

        # Store dimension table
        store_rows = []
        for i in range(num_stores):
            if i == 0:
                a_value_type, domain = "High", "Headquarters Direct"
            elif i == 1:
                a_value_type, domain = "High", "Regional Focus"
            else:
                a_value_type = self._py_rng.choice(A_VALUE_TYPES)
                domain = self._py_rng.choice(PRIVATE_DOMAIN_TYPES)
            # Some brand names are left empty to exercise missing-value handling
            brand = None if (i > 1 and i % 6 == 5) else self._py_rng.choice(BRANDS)
            if i < 2:
                opening = today - pd.Timedelta(days=1000)
            else:
                opening = today - pd.Timedelta(days=self._py_rng.randint(100, 1000))
            store_rows.append(
                {
                    "store_key": 1000 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self._py_rng.choice(ORG_PATHS),
                    "private_domain_type": domain,
                    "a_value_type": a_value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(store_rows)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])

        # Sales detail table
        sales_rows = []
        for j in range(num_sales):
            idx = j if j < num_stores else self._py_rng.randrange(num_stores)
            store = store_rows[idx]
            trans_date = today - pd.Timedelta(days=self._py_rng.randint(0, 540))
            amount = round(self._py_rng.uniform(100.0, 8000.0), 2)
            roll = self._py_rng.random()
            if roll < 0.03:
                amount = None  # NULL amount
            elif roll < 0.06:
                amount = -round(amount / 10, 2)  # abnormal non-positive amount
            sales_rows.append(
                {
                    "store_key": store["store_key"],
                    "store_id": store["store_id"],
                    "trans_date": trans_date,
                    "amount": amount,
                    "biz_id": self._py_rng.choice(biz_ids),
                }
            )

        # Inject some duplicated transaction records
        for _ in range(num_sales // 20):
            if not sales_rows:
                break
            src = self._py_rng.choice(sales_rows)
            dup = dict(src)
            dup["amount"] = round(self._py_rng.uniform(100.0, 8000.0), 2)
            sales_rows.append(dup)

        sales_cols = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
        sales_df = pd.DataFrame(sales_rows, columns=sales_cols)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        sales_df = sales_df.sample(frac=1, random_state=self.seed).reset_index(drop=True)

        return store_df, sales_df, warehouse_df
