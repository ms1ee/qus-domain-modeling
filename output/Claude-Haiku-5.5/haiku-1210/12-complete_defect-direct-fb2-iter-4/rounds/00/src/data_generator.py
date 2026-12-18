"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store dimension table  (store_key, store_id, brand_name, org_path,
                            private_domain_type, a_value_type, opening_date)
  * sales detail table     (trans_date, store_key, amount, biz_id)
  * warehouse table        (biz_id, git_repo)

The sales table intentionally contains a small share of dirty records
(NULL amounts, non-positive amounts, transactions before the store opening
date and duplicated rows) so that the cleansing logic has real work to do.
"""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    BRANDS = ["Luxe Maison", "Aurora Jewels", "Velvet Atelier", "Crown Essence"]
    PRIVATE_DOMAIN_TYPES = [
        "WeChat Mini Program",
        "Official Account",
        "App Member",
        "Community Group",
    ]
    LOWER_VALUE_TYPES = ["Normal Value", "Low Value"]
    NUM_BUSINESS_GROUPS = 5
    OPENING_START = datetime(2018, 1, 1)
    OPENING_END = datetime(2023, 12, 31)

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
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        warehouse_df = self._generate_warehouse()
        store_df = self._generate_stores(int(num_stores))
        sales_df = self._generate_sales(store_df, warehouse_df, int(num_sales))
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Warehouse information table
    # ------------------------------------------------------------------ #
    def _generate_warehouse(self):
        biz_ids = [f"BIZ{i:03d}" for i in range(1, self.NUM_BUSINESS_GROUPS + 1)]
        repos = [f"warehouse-repo-{i:02d}" for i in range(1, self.NUM_BUSINESS_GROUPS + 1)]
        return pd.DataFrame({"biz_id": biz_ids, "git_repo": repos},
                            columns=self.WAREHOUSE_COLUMNS)

    # ------------------------------------------------------------------ #
    # Store dimension table
    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores):
        span_days = (self.OPENING_END - self.OPENING_START).days
        records = []
        for i in range(max(0, num_stores)):
            store_id = f"S{i + 1:04d}"
            if self.rng.random() < 0.1:
                brand = None  # missing brand, to be filled during cleansing
            else:
                brand = str(self.rng.choice(self.BRANDS))
            region = int(self.rng.integers(1, 5))
            city = int(self.rng.integers(1, 20))
            org_path = f"Region-{region}/City-{city}/{store_id}"
            private_domain = str(self.rng.choice(self.PRIVATE_DOMAIN_TYPES))
            # Every other store is High Value, so at least one always exists
            if i % 2 == 0:
                a_value_type = "High Value"
            else:
                a_value_type = str(self.rng.choice(self.LOWER_VALUE_TYPES))
            opening = self.OPENING_START + timedelta(
                days=int(self.rng.integers(0, span_days + 1)))
            records.append({
                "store_key": i + 1,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_domain,
                "a_value_type": a_value_type,
                "opening_date": pd.Timestamp(opening),
            })
        store_df = pd.DataFrame(records, columns=self.STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    # ------------------------------------------------------------------ #
    # Sales detail table
    # ------------------------------------------------------------------ #
    def _generate_sales(self, store_df, warehouse_df, num_sales):
        if store_df.empty or warehouse_df.empty or num_sales <= 0:
            return pd.DataFrame(columns=self.SALES_COLUMNS)

        now = pd.Timestamp(datetime.now()).normalize()
        store_keys = store_df["store_key"].tolist()
        openings = [pd.Timestamp(x).normalize() for x in store_df["opening_date"]]
        biz_ids = warehouse_df["biz_id"].tolist()

        # each row: [trans_date, store_index, amount, biz_id]
        rows = []
        for _ in range(num_sales):
            s_idx = int(self.rng.integers(0, len(store_keys)))
            opening = openings[s_idx]
            span = max(0, (now - opening).days)
            offset = int(self.rng.integers(0, span + 1))
            trans_date = opening + pd.Timedelta(days=offset)
            amount = round(float(self.rng.uniform(20.0, 5000.0)), 2)
            biz = biz_ids[int(self.rng.integers(0, len(biz_ids)))]
            rows.append([trans_date, s_idx, amount, biz])

        n = len(rows)

        def pick(k):
            return self.rng.choice(n, size=min(k, n), replace=False)

        k = max(1, int(round(n * 0.03)))

        # NULL amounts
        for i in pick(k):
            rows[int(i)][2] = None
        # non-positive amounts
        for i in pick(k):
            if self.rng.random() < 0.5:
                rows[int(i)][2] = 0.0
            else:
                rows[int(i)][2] = -round(float(self.rng.uniform(1.0, 500.0)), 2)
        # transactions dated before the store opening date
        for i in pick(k):
            s_idx = rows[int(i)][1]
            days_before = int(self.rng.integers(1, 365))
            rows[int(i)][0] = openings[s_idx] - pd.Timedelta(days=days_before)
        # duplicated transactions (same biz_id, trans_date, store)
        for _ in range(k):
            src = int(self.rng.integers(0, n))
            dst = int(self.rng.integers(0, n))
            rows[dst] = list(rows[src])

        records = [{
            "trans_date": r[0],
            "store_key": store_keys[r[1]],
            "amount": r[2],
            "biz_id": r[3],
        } for r in rows]
        sales_df = pd.DataFrame(records, columns=self.SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df
