"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store_df     : store dimension table
  * sales_df     : sales detail table
  * warehouse_df : warehouse information table
The generated data deliberately contains a few dirty records (missing brand
names, NULL / non-positive amounts, transactions before store opening, and
duplicated rows) so that the cleansing logic of DataProcessor is exercised.
"""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

HIGH_VALUE = "High Value"
STANDARD_VALUE = "Standard Value"
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Community Group"]
BRAND_NAMES = ["Lumiere", "Aurora Atelier", "Veloura", "Maison Sol", "Crest & Co"]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
    "HQ/Central/Wuhan",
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
    """Creates simulated store, sales and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        self.rng = np.random.default_rng(self.seed)
        now = datetime.now()

        warehouse_df = self._generate_warehouses(max(1, min(5, num_stores)))
        store_df = self._generate_stores(num_stores, now)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, now)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Table builders
    # ------------------------------------------------------------------ #
    def _generate_warehouses(self, count):
        rows = [
            {"biz_id": f"BG{i + 1:02d}", "git_repo": f"WH{i + 1:03d}"}
            for i in range(count)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_stores(self, count, now):
        rows = []
        for i in range(count):
            if i == 0:
                # Guarantee at least one qualifying high-value store.
                a_type = HIGH_VALUE
                domain_type = PRIVATE_DOMAIN_TYPES[0]
            else:
                a_type = HIGH_VALUE if self.rng.random() < 0.6 else STANDARD_VALUE
                domain_type = PRIVATE_DOMAIN_TYPES[
                    int(self.rng.integers(len(PRIVATE_DOMAIN_TYPES)))
                ]
            if self.rng.random() < 0.1:
                brand = None  # missing brand, to be filled during cleansing
            else:
                brand = BRAND_NAMES[int(self.rng.integers(len(BRAND_NAMES)))]
            org_path = ORG_PATHS[int(self.rng.integers(len(ORG_PATHS)))]
            days_open = int(self.rng.integers(365 * 2, 365 * 4))
            opening = pd.Timestamp((now - timedelta(days=days_open)).date())
            rows.append(
                {
                    "store_key": 1001 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain_type,
                    "a_value_type": a_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_sales(self, stores, warehouse, count, now):
        if count == 0 or stores.empty:
            return pd.DataFrame(columns=SALES_COLUMNS)

        biz_ids = warehouse["biz_id"].tolist()
        today = pd.Timestamp(now.date())
        rows = []
        for _ in range(count):
            store = stores.iloc[int(self.rng.integers(len(stores)))]
            opening = pd.Timestamp(store["opening_date"])
            span = max(1, (today - opening).days)
            trans_date = opening + pd.Timedelta(days=int(self.rng.integers(0, span)))
            amount = round(float(self.rng.uniform(20.0, 2000.0)), 2)

            roll = self.rng.random()
            if roll < 0.03:
                amount = None  # NULL amount
            elif roll < 0.06:
                amount = -abs(amount)  # invalid non-positive amount
            elif roll < 0.09:
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 30)))

            biz_id = biz_ids[int(self.rng.integers(len(biz_ids)))]
            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": int(store["store_key"]),
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

        # Inject duplicated records to exercise deduplication.
        dup_count = max(1, int(count * 0.03))
        dup_idx = self.rng.integers(0, len(rows), size=dup_count)
        rows.extend(dict(rows[int(i)]) for i in dup_idx)

        df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        df = df.sample(frac=1.0, random_state=self.seed).reset_index(drop=True)
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
