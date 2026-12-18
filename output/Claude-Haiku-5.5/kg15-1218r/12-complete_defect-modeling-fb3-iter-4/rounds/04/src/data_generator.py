"""Simulated multi-source data generator for the high-value store analytics tool."""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = [
    "Luxe Atelier",
    "Maison Orchid",
    "Aurora Jewels",
    "Vista Timepieces",
    "Serenity Beauty",
]
ORG_REGIONS = ["East", "South", "North", "West"]
PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Official Account",
    "Brand App",
    "Enterprise WeChat",
]
BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]
HIGH_VALUE_TYPE = "High Value"
STANDARD_VALUE_TYPE = "Standard Value"


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables.

    The generated data intentionally contains dirty records (NULL amounts,
    non-positive amounts, transactions before store opening, duplicates) so
    that the cleansing logic of the DataProcessor can be exercised. The first
    sales row of every store is always clean, so every store has at least one
    valid transaction to analyse.
    """

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores):
        rng = self._rng
        today = pd.Timestamp(datetime.now().date())
        rows = []
        for i in range(num_stores):
            opening = today - pd.Timedelta(days=int(rng.integers(400, 1500)))
            brand = BRANDS[i % len(BRANDS)] if i % 7 != 6 else None
            rows.append(
                {
                    "store_key": 1001 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": (
                        f"HQ/{ORG_REGIONS[i % len(ORG_REGIONS)]}"
                        f"/Region{i % 3 + 1}/Store{i + 1:04d}"
                    ),
                    "private_domain_type": PRIVATE_DOMAIN_TYPES[
                        i % len(PRIVATE_DOMAIN_TYPES)
                    ],
                    "a_value_type": HIGH_VALUE_TYPE if i % 2 == 0 else STANDARD_VALUE_TYPE,
                    "opening_date": opening.normalize(),
                }
            )
        store_df = pd.DataFrame(rows)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_sales(self, store_df, num_sales):
        rng = self._rng
        today = pd.Timestamp(datetime.now().date())
        store_records = store_df.to_dict("records")
        num_store_records = len(store_records)
        records = []
        for i in range(num_sales):
            store = store_records[i % num_store_records]
            opening = pd.Timestamp(store["opening_date"])
            span_days = max(0, (today - opening).days)
            offset = int(rng.integers(0, span_days + 1))
            trans_date = opening + pd.Timedelta(days=offset)
            amount = round(float(rng.uniform(50, 5000)), 2)
            biz_id = BIZ_IDS[int(rng.integers(len(BIZ_IDS)))]

            # Inject dirty data for cleansing tests. The first pass over the
            # stores (i < num_store_records) is always clean so that every
            # store keeps at least one valid transaction.
            if i >= num_store_records:
                if i % 13 == 5:
                    amount = np.nan  # NULL amount
                elif i % 17 == 3:
                    amount = 0.0 if i % 2 else -amount  # non-positive amount
                elif i % 19 == 7:
                    # transaction earlier than store opening date
                    trans_date = opening - pd.Timedelta(days=int(rng.integers(5, 60)))

            rec = {
                "trans_date": trans_date,
                "store_key": int(store["store_key"]),
                "store_id": store["store_id"],
                "amount": amount,
                "biz_id": biz_id,
            }
            records.append(rec)
            if i >= num_store_records and i % 23 == 11:
                records.append(dict(rec))  # exact duplicate record

        sales_df = pd.DataFrame(
            records, columns=["trans_date", "store_key", "store_id", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce").astype(float)
        return sales_df

    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": BIZ_IDS,
                "git_repo": [f"wh-{b.lower()}" for b in BIZ_IDS],
            }
        )
