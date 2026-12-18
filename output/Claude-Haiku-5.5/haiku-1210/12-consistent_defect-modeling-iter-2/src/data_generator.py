"""Simulated multi-source data generation for high-value store analytics.

Produces three pandas DataFrames that mimic the source tables described in the PRD:
store dimension table, sales detail table and warehouse information table.
"""

import numpy as np
import pandas as pd

PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
VALID_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
BRANDS = ["Aurora Luxe", "Maison Verde", "Nordic Pine", "Crimson Atelier", "Solstice Home"]
ORG_PATHS = [
    "HQ/East/Region1",
    "HQ/West/Region2",
    "HQ/North/Region3",
    "HQ/South/Region4",
]
WAREHOUSES = [
    ("BIZ001", "wh-east-repo"),
    ("BIZ002", "wh-west-repo"),
    ("BIZ003", "wh-north-repo"),
]
RANDOM_SEED = 42


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self):
        self.rng = np.random.default_rng(RANDOM_SEED)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames.

        store_df columns: store_key, store_id, brand_name, org_path,
                          private_domain_type, a_value_type, opening_date
        sales_df columns: trans_date, store_key, biz_id, amount
        warehouse_df columns: biz_id, git_repo

        The generated data contains a small amount of realistic dirt
        (missing brands, NULL amounts, non-positive amounts, transactions
        before opening, duplicated transactions) so that the cleansing
        pipeline has something to do.
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp.now().normalize()

        store_records = []
        for i in range(num_stores):
            is_high = (i % 2 == 0)
            if is_high:
                private_type = VALID_PRIVATE_DOMAIN_TYPES[(i // 2) % len(VALID_PRIVATE_DOMAIN_TYPES)]
                a_value = "High"
            else:
                private_type = PRIVATE_DOMAIN_TYPES[i % len(PRIVATE_DOMAIN_TYPES)]
                a_value = "Low"
            brand = None if self.rng.random() < 0.1 else BRANDS[i % len(BRANDS)]
            opening = today - pd.Timedelta(days=int(self.rng.integers(900, 2200)))
            store_records.append({
                "store_key": f"SK{i + 1:04d}",
                "store_id": f"S{i + 1:04d}",
                "brand_name": brand,
                "org_path": ORG_PATHS[i % len(ORG_PATHS)],
                "private_domain_type": private_type,
                "a_value_type": a_value,
                "opening_date": opening,
            })

        sales_records = []
        for _ in range(num_sales):
            store = store_records[int(self.rng.integers(0, num_stores))]
            span = max((today - store["opening_date"]).days, 0)
            offset = int(self.rng.integers(0, span + 1))
            trans_date = store["opening_date"] + pd.Timedelta(days=offset)
            amount = round(float(self.rng.uniform(20.0, 800.0)), 2)

            r = self.rng.random()
            if r < 0.03:
                amount = None  # NULL amount
            elif r < 0.05:
                amount = -amount  # non-positive amount
            elif r < 0.06:
                # transaction earlier than store opening date
                trans_date = store["opening_date"] - pd.Timedelta(days=int(self.rng.integers(1, 30)))

            wh = WAREHOUSES[int(self.rng.integers(0, len(WAREHOUSES)))]
            sales_records.append({
                "trans_date": trans_date,
                "store_key": store["store_key"],
                "biz_id": wh[0],
                "amount": amount,
            })

        # Inject a few duplicated transactions for the deduplication step.
        dup_count = num_sales // 20
        for _ in range(dup_count):
            src = sales_records[int(self.rng.integers(0, len(sales_records)))]
            sales_records.append(dict(src))

        store_df = pd.DataFrame(store_records, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])

        sales_df = pd.DataFrame(sales_records, columns=[
            "trans_date", "store_key", "biz_id", "amount",
        ])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")

        warehouse_df = pd.DataFrame(WAREHOUSES, columns=["biz_id", "git_repo"])

        return store_df, sales_df, warehouse_df
