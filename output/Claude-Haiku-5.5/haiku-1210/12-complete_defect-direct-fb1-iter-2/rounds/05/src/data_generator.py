"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  - store dimension table (store_key, store_id, brand_name, org_path,
    private_domain_type, a_value_type, opening_date)
  - sales detail table (store_key, store_id, biz_id, trans_date, amount)
  - warehouse information table (biz_id, git_repo)

A small share of dirty records (NULL amounts, non-positive amounts,
transactions before the store opening date, duplicates, missing brands)
is injected so that the cleansing steps of the processor have real work to do.
The number of rows in each table always matches the requested counts.
"""

from datetime import datetime

import numpy as np
import pandas as pd


BRAND_NAMES = [
    "Luxora",
    "Aurelia",
    "Maison Vert",
    "Crest & Co",
    "Velvet Lane",
    "Noble Oak",
]
PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Official App",
    "Enterprise WeCom",
    "Member Community",
]
REGIONS = ["East", "South", "North", "West"]

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]
SALES_COLUMNS = ["store_key", "store_id", "biz_id", "trans_date", "amount"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))

        store_df = self._generate_store_table(num_stores)
        warehouse_df = self._generate_warehouse_table(num_stores)
        sales_df = self._generate_sales_table(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Store dimension table
    # ------------------------------------------------------------------
    def _generate_store_table(self, n):
        high_flags = self.rng.random(n) < 0.4
        high_flags[0] = True  # guarantee at least one high-value store

        rows = []
        for i in range(n):
            store_key = i + 1
            store_id = f"S{store_key:04d}"
            if self.rng.random() < 0.1:
                brand = None  # simulate missing brand information
            else:
                brand = str(self.rng.choice(BRAND_NAMES))
            region = str(self.rng.choice(REGIONS))
            city = f"City{int(self.rng.integers(1, 9)):02d}"
            org_path = f"{region}/{city}/{store_id}"
            private_domain_type = str(self.rng.choice(PRIVATE_DOMAIN_TYPES))
            a_value_type = "High Value" if high_flags[i] else "Normal Value"
            opening_date = pd.Timestamp("2018-01-01") + pd.Timedelta(
                days=int(self.rng.integers(0, 365 * 5))
            )
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_domain_type,
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    # ------------------------------------------------------------------
    # Warehouse information table
    # ------------------------------------------------------------------
    def _generate_warehouse_table(self, n):
        num_biz = max(3, n // 2 + 1)
        rows = [
            {"biz_id": f"BIZ{i:03d}", "git_repo": f"WH-{i:03d}"}
            for i in range(1, num_biz + 1)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    # ------------------------------------------------------------------
    # Sales detail table
    # ------------------------------------------------------------------
    def _generate_sales_table(self, store_df, warehouse_df, num_sales):
        if num_sales == 0 or store_df.empty or warehouse_df.empty:
            return pd.DataFrame(columns=SALES_COLUMNS)

        n_store = len(store_df)
        high_pos = np.flatnonzero(store_df["a_value_type"].to_numpy() == "High Value")

        positions = self.rng.integers(0, n_store, size=num_sales)
        if len(high_pos) > 0:
            use_high = self.rng.random(num_sales) < 0.6
            picks = self.rng.choice(high_pos, size=num_sales)
            positions = np.where(use_high, picks, positions)
            positions[0] = high_pos[0]

        biz_ids = warehouse_df["biz_id"].to_numpy()
        today = pd.Timestamp(datetime.now().date())
        window_start_limit = today - pd.Timedelta(days=3 * 365)

        records = []
        for k, pos in enumerate(positions):
            store = store_df.iloc[int(pos)]
            opening = pd.Timestamp(store["opening_date"])
            start = max(opening, window_start_limit)
            span = max(0, (today - start).days)
            trans_date = start + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            amount = round(float(self.rng.lognormal(mean=7.0, sigma=0.6)), 2)
            biz_id = str(self.rng.choice(biz_ids))

            # Inject dirty records (never on the first row so output is non-empty)
            if k > 0:
                r = self.rng.random()
                if r < 0.02:
                    amount = None  # NULL amount
                elif r < 0.04:
                    amount = -abs(amount) if self.rng.random() < 0.5 else 0.0
                elif r < 0.05:
                    trans_date = opening - pd.Timedelta(days=5)  # before opening

            records.append(
                {
                    "store_key": int(store["store_key"]),
                    "store_id": store["store_id"],
                    "biz_id": biz_id,
                    "trans_date": trans_date,
                    "amount": amount,
                }
            )

        # Inject duplicate transaction records by overwriting existing rows with
        # copies of other rows, so the total row count stays exactly num_sales.
        n_dup = int(0.03 * len(records))
        if n_dup > 0 and len(records) > 1:
            targets = self.rng.choice(
                np.arange(1, len(records)),
                size=min(n_dup, len(records) - 1),
                replace=False,
            )
            sources = self.rng.choice(len(records), size=len(targets), replace=True)
            for t, s in zip(targets, sources):
                records[int(t)] = dict(records[int(s)])

        sales_df = pd.DataFrame(records, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df.reset_index(drop=True)
