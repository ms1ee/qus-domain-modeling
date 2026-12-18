"""Simulated multi-source data generator for high-value retail store analytics."""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = ["Lumiere", "Aurora Atelier", "Velvet Oak", "Crest and Co", "Nova Luxe"]
    PRIVATE_DOMAIN_TYPES = [
        "Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "Store App",
        "Offline Membership",
    ]
    RELEVANT_PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat"]
    REGIONS = ["East", "South", "North", "West"]
    NUM_WAREHOUSES = 5
    HISTORY_DAYS = 365
    MIN_OPENING_AGE_DAYS = 400
    MAX_OPENING_AGE_DAYS = 1000
    ANOMALY_RATE = 0.05
    BRAND_MISSING_RATE = 0.10

    def __init__(self, seed: int = 42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores: int, num_sales: int):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames.

        sales_df contains exactly num_sales rows (including injected anomalies,
        which the cleansing step is expected to remove).
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be at least 1")

        rng = self._rng
        today = pd.Timestamp(datetime.now().date())

        # ---- warehouse table ----
        warehouse_rows = []
        for j in range(self.NUM_WAREHOUSES):
            region = self.REGIONS[j % len(self.REGIONS)].lower()
            warehouse_rows.append(
                {"biz_id": f"BIZ{j + 1:03d}", "git_repo": f"wh-{region}-{j + 1:02d}"}
            )
        warehouse_df = pd.DataFrame(warehouse_rows, columns=["biz_id", "git_repo"])
        biz_ids = warehouse_df["biz_id"].tolist()

        # ---- store dimension table ----
        store_rows = []
        for i in range(num_stores):
            is_high = (i % 2 == 0)
            if is_high:
                private_type = str(rng.choice(self.RELEVANT_PRIVATE_DOMAIN_TYPES))
            else:
                private_type = str(rng.choice(self.PRIVATE_DOMAIN_TYPES))
            brand = None if rng.random() < self.BRAND_MISSING_RATE else str(rng.choice(self.BRANDS))
            opening = today - pd.Timedelta(
                days=int(rng.integers(self.MIN_OPENING_AGE_DAYS, self.MAX_OPENING_AGE_DAYS + 1))
            )
            region = self.REGIONS[i % len(self.REGIONS)]
            store_rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"ST{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": f"Group/{region}/Region-{i % 3 + 1}/Store-{i + 1:04d}",
                    "private_domain_type": private_type,
                    "opening_date": opening,
                    "a_value_type": "High Value" if is_high else "Standard Value",
                }
            )
        store_df = pd.DataFrame(
            store_rows,
            columns=[
                "store_key",
                "store_id",
                "brand_name",
                "org_path",
                "private_domain_type",
                "opening_date",
                "a_value_type",
            ],
        )
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])

        # ---- sales detail table (exactly num_sales rows) ----
        earliest_allowed = today - pd.Timedelta(days=self.HISTORY_DAYS)
        sales_rows = []
        openings = []
        for i in range(num_sales):
            store = store_rows[i % num_stores]
            opening = store["opening_date"]
            start = max(opening, earliest_allowed)
            span = (today - start).days
            trans_date = start + pd.Timedelta(days=int(rng.integers(0, span + 1)))
            amount = round(float(rng.uniform(50.0, 2000.0)), 2)
            sales_rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": str(rng.choice(biz_ids)),
                }
            )
            openings.append(opening)

        n = len(sales_rows)
        anomaly_count = max(1, int(n * self.ANOMALY_RATE))

        # Missing amounts
        for idx in rng.choice(n, size=anomaly_count, replace=False):
            sales_rows[idx]["amount"] = None

        # Non-positive amounts
        for idx in rng.choice(n, size=anomaly_count, replace=False):
            sales_rows[idx]["amount"] = (
                float(-abs(rng.uniform(1.0, 500.0))) if rng.random() < 0.5 else 0.0
            )

        # Transactions dated before store opening
        for idx in rng.choice(n, size=anomaly_count, replace=False):
            if sales_rows[idx]["amount"] is None:
                continue
            days_before = int(rng.integers(1, 31))
            sales_rows[idx]["trans_date"] = openings[idx] - pd.Timedelta(days=days_before)

        # Duplicated records: overwrite some rows with copies of other rows,
        # keeping the total row count equal to num_sales.
        if n > 1:
            dup_count = max(1, int(n * self.ANOMALY_RATE))
            targets = rng.choice(n, size=min(dup_count, n - 1), replace=False)
            for dst in targets:
                src_candidates = [k for k in range(n) if k != dst]
                src = int(rng.choice(src_candidates))
                sales_rows[dst] = dict(sales_rows[src])

        order = rng.permutation(len(sales_rows))
        sales_rows = [sales_rows[k] for k in order]
        sales_df = pd.DataFrame(
            sales_rows, columns=["trans_date", "store_key", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        sales_df = sales_df.reset_index(drop=True)
        store_df = store_df.reset_index(drop=True)

        return store_df, sales_df, warehouse_df
