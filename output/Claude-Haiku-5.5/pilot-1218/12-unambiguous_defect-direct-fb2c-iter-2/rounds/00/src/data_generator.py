"""Simulated multi-source data generator for high-value store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


RELEVANT_PRIVATE_DOMAIN_TYPES = (
    "Private Domain Community",
    "Mini Program Member",
    "Official Account Fans",
)
NON_RELEVANT_PRIVATE_DOMAIN_TYPE = "Offline Only"

BRANDS = ["Luxora", "Aurelle", "Maison Kin", "Velour", "Noble Oak"]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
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


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        rng = self._rng

        now = pd.Timestamp(datetime.now().date())

        # Warehouse information table (business group -> warehouse code)
        num_biz = max(2, num_stores // 3 + 1)
        biz_ids = [f"BIZ{i + 1:03d}" for i in range(num_biz)]
        warehouse_df = pd.DataFrame(
            {
                "biz_id": biz_ids,
                "git_repo": [f"WH{i + 1:03d}" for i in range(num_biz)],
            },
            columns=WAREHOUSE_COLUMNS,
        )

        # Store dimension table
        store_rows = []
        for i in range(num_stores):
            if i == 0:
                value_type = "High Value"
                domain = RELEVANT_PRIVATE_DOMAIN_TYPES[0]
            else:
                value_type = "High Value" if rng.random() < 0.6 else "Standard Value"
                if rng.random() < 0.85:
                    domain = RELEVANT_PRIVATE_DOMAIN_TYPES[
                        int(rng.integers(len(RELEVANT_PRIVATE_DOMAIN_TYPES)))
                    ]
                else:
                    domain = NON_RELEVANT_PRIVATE_DOMAIN_TYPE
            brand = None if rng.random() < 0.05 else BRANDS[int(rng.integers(len(BRANDS)))]
            opening = now - pd.Timedelta(days=int(rng.integers(900, 1500)))
            store_rows.append(
                {
                    "store_key": i + 1,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": ORG_PATHS[int(rng.integers(len(ORG_PATHS)))],
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(store_rows, columns=STORE_COLUMNS)
        openings = store_df["opening_date"].tolist()
        store_keys = store_df["store_key"].tolist()

        # Sales detail table
        sales_rows = []
        for j in range(num_sales):
            idx = j % num_stores
            opening = openings[idx]
            biz = biz_ids[int(rng.integers(num_biz))]
            trans = now - pd.Timedelta(days=int(rng.integers(0, 720)))
            amount = round(float(rng.uniform(50, 3000)), 2)
            r = rng.random()
            if r < 0.03:
                amount = None  # NULL amount
            elif r < 0.06:
                amount = -amount  # abnormal non-positive amount
            elif r < 0.08:
                trans = opening - pd.Timedelta(days=int(rng.integers(1, 30)))  # before opening
            sales_rows.append(
                {
                    "trans_date": trans,
                    "store_key": store_keys[idx],
                    "amount": amount,
                    "biz_id": biz,
                }
            )
        sales_df = pd.DataFrame(sales_rows, columns=SALES_COLUMNS)

        # Inject some duplicated transaction records
        if len(sales_df) > 0:
            n_dup = max(1, int(len(sales_df) * 0.03))
            dup_idx = rng.choice(len(sales_df), size=n_dup, replace=False)
            sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx]], ignore_index=True)

        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return store_df, sales_df, warehouse_df
