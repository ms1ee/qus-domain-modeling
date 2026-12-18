"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = ["Luxe Atelier", "Aurora Jewels", "Maison Verde", "Velvet Timepiece", "Crest Boutique"]
    DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Mini Program", "Community Group"]
    REGIONS = ["East", "South", "North", "West"]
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
    SALES_COLUMNS = ["store_key", "store_id", "trans_date", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed: int = 42) -> None:
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores: int, num_sales: int):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be a non-negative integer")

        rng = self.rng
        now = pd.Timestamp(datetime.now()).normalize()

        # Warehouse information table: one row per business group.
        num_biz = max(1, (num_stores + 2) // 3)
        biz_ids = [f"BIZ{i + 1:03d}" for i in range(num_biz)]
        warehouse_df = pd.DataFrame(
            {
                "biz_id": biz_ids,
                "git_repo": [f"WH-{i + 1:03d}" for i in range(num_biz)],
            },
            columns=self.WAREHOUSE_COLUMNS,
        )

        # Store dimension table.
        store_records = []
        store_biz = {}
        for i in range(num_stores):
            store_key = i + 1
            brand = self.BRANDS[int(rng.integers(len(self.BRANDS)))]
            if rng.random() < 0.1:
                brand = None  # simulate missing brand names
            if i == 0 or rng.random() < 0.5:
                value_type = "High Value"
            else:
                value_type = self.OTHER_VALUE_TYPES[int(rng.integers(len(self.OTHER_VALUE_TYPES)))]
            if i == 0:
                domain = "Headquarters Direct"
            else:
                domain = self.DOMAIN_TYPES[int(rng.integers(len(self.DOMAIN_TYPES)))]
            opening = now - pd.Timedelta(days=int(rng.integers(400, 1200)))
            region = self.REGIONS[int(rng.integers(len(self.REGIONS)))]
            store_records.append(
                {
                    "store_key": store_key,
                    "store_id": f"S{store_key:05d}",
                    "brand_name": brand,
                    "org_path": f"HQ/{region}/Region-{(i % 5) + 1}/Store-{store_key:05d}",
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
            store_biz[store_key] = biz_ids[i % num_biz]

        store_df = pd.DataFrame(store_records, columns=self.STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])

        # Sales detail table, including some injected quality issues.
        sales_records = []
        for _ in range(num_sales):
            idx = int(rng.integers(num_stores))
            store = store_records[idx]
            opening = pd.Timestamp(store["opening_date"])
            span_days = max(0, (now - opening).days)
            if rng.random() < 0.04:
                # outlier: transaction before the store opening date
                trans = opening - pd.Timedelta(days=int(rng.integers(1, 60)))
            else:
                trans = opening + pd.Timedelta(days=int(rng.integers(0, span_days + 1)))

            u = rng.random()
            if u < 0.03:
                amount = np.nan  # NULL amount
            elif u < 0.06:
                amount = float(rng.choice([0.0, -round(float(rng.uniform(1, 500)), 2)]))
            else:
                amount = round(float(rng.uniform(20, 5000)), 2)

            sales_records.append(
                {
                    "store_key": store["store_key"],
                    "store_id": store["store_id"],
                    "trans_date": trans,
                    "amount": amount,
                    "biz_id": store_biz[store["store_key"]],
                }
            )

        sales_df = pd.DataFrame(sales_records, columns=self.SALES_COLUMNS)
        if len(sales_df) > 0:
            n_dup = int(round(0.03 * len(sales_df)))
            if n_dup > 0:
                dup_rows = sales_df.sample(n=n_dup, random_state=int(rng.integers(0, 2**31 - 1)))
                sales_df = pd.concat([sales_df, dup_rows], ignore_index=True)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        sales_df = sales_df.sample(frac=1, random_state=self.seed).reset_index(drop=True)

        return store_df, sales_df, warehouse_df
