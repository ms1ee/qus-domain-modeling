"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames that mimic the source tables described in the PRD:
store dimension table, sales detail table and warehouse information table.
The generator deliberately injects a few dirty records (NULL amounts, negative
amounts, transactions before the store opening date, missing brand names) so that
the cleansing logic of the data processor has something to remove.
"""

import random
from datetime import date, timedelta

import pandas as pd


class DataGenerator:
    BRANDS = ["Luxe Atelier", "Aurora Jewelry", "Velvet Watch", "Maison Noir", "Crystal Bloom"]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = ["Membership", "Mini Program", "Enterprise WeChat", "Offline Only"]
    WAREHOUSES = [
        ("BIZ001", "wh-east-core"),
        ("BIZ002", "wh-north-core"),
        ("BIZ003", "wh-south-core"),
        ("BIZ004", "wh-west-core"),
    ]
    OPENING_START = date(2018, 1, 1)
    OPENING_SPAN_DAYS = 1500
    ACTIVE_WINDOW_DAYS = 900

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        rng = self._rng
        today = date.today()

        store_rows = []
        for i in range(num_stores):
            store_key = i + 1
            opening = self.OPENING_START + timedelta(days=rng.randint(0, self.OPENING_SPAN_DAYS))
            brand = None if i % 4 == 3 else rng.choice(self.BRANDS)
            value_type = "High Value" if (i == 0 or rng.random() < 0.6) else "Standard"
            store_rows.append(
                {
                    "store_key": store_key,
                    "store_id": f"S{store_key:05d}",
                    "brand_name": brand,
                    "org_path": rng.choice(self.ORG_PATHS),
                    "private_domain_type": self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)],
                    "opening_date": opening,
                    "a_value_type": value_type,
                }
            )

        sales_rows = []
        for j in range(num_sales):
            store = store_rows[j % num_stores]
            opening = store["opening_date"]
            start, span = self._trade_window(opening, today)
            trans = start + timedelta(days=rng.randint(0, span))
            amount = round(rng.uniform(50.0, 5000.0), 2)

            # Injected dirty records for the cleansing step.
            if j % 19 == 11:
                trans = opening - timedelta(days=rng.randint(1, 30))
            if j % 17 == 3:
                amount = -amount
            if j % 13 == 7:
                amount = None

            biz_id, _ = rng.choice(self.WAREHOUSES)
            sales_rows.append(
                {
                    "trans_date": trans,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": biz_id,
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

        sales_df = pd.DataFrame(
            sales_rows, columns=["trans_date", "store_key", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")

        warehouse_df = pd.DataFrame(self.WAREHOUSES, columns=["biz_id", "git_repo"])

        return store_df, sales_df, warehouse_df

    def _trade_window(self, opening, today):
        """Return (start_date, span_days) for generating transactions of one store."""
        start = max(opening, today - timedelta(days=self.ACTIVE_WINDOW_DAYS))
        if start > today:
            start = today
        span = (today - start).days
        return start, span
