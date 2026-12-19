"""Simulated multi-source data generator for high-value retail store analytics."""

import random
from datetime import timedelta

import pandas as pd

BRANDS = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Velvet Timepiece",
    "Noble Leather",
    "Crystal Cosmetics",
    "Oriental Silk",
]

ORG_PATHS = [
    "HQ/East/Shanghai/Flagship",
    "HQ/East/Hangzhou/Mall",
    "HQ/North/Beijing/Central",
    "HQ/South/Shenzhen/Plaza",
    "HQ/West/Chengdu/Center",
]

# The first three types are relevant private domain types; the last one is not.
PRIVATE_DOMAIN_TYPES = [
    "Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "Offline Only",
]

BUSINESS_GROUPS = ["BG001", "BG002", "BG003", "BG004"]

WAREHOUSE_REPOS = {
    "BG001": "wh-shanghai-01",
    "BG002": "wh-beijing-02",
    "BG003": "wh-shenzhen-03",
    "BG004": "wh-chengdu-04",
}


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
    ]
    SALES_COLUMNS = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)
        today = pd.Timestamp.now().normalize()

        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rng = self._rng
        relevant_pool = PRIVATE_DOMAIN_TYPES[:3]
        rows = []
        for i in range(num_stores):
            store_key = f"SK{i + 1:05d}"
            store_id = f"S{i + 1:05d}"
            brand = None if rng.random() < 0.08 else rng.choice(BRANDS)
            org_path = rng.choice(ORG_PATHS)
            if i == 0 or rng.random() < 0.75:
                private_domain = rng.choice(relevant_pool)
            else:
                private_domain = rng.choice(PRIVATE_DOMAIN_TYPES)
            a_value_type = "High Value" if i % 3 != 2 else "Normal Value"
            opening_date = today - timedelta(days=rng.randint(400, 2500))
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_domain,
                    "a_value_type": a_value_type,
                    "opening_date": pd.Timestamp(opening_date),
                }
            )
        store_df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_warehouses(self):
        rows = [
            {"biz_id": biz_id, "git_repo": WAREHOUSE_REPOS[biz_id]}
            for biz_id in BUSINESS_GROUPS
        ]
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, num_sales, today):
        rng = self._rng
        store_records = store_df.to_dict("records")
        rows = []
        if not store_records:
            return pd.DataFrame(rows, columns=self.SALES_COLUMNS)

        for k in range(num_sales):
            if k < len(store_records):
                store = store_records[k]
            else:
                store = rng.choice(store_records)
            opening = pd.Timestamp(store["opening_date"])
            window_start = max(opening, today - timedelta(days=730))
            span = max((today - window_start).days, 1)
            trans_date = window_start + timedelta(days=rng.randrange(span))
            amount = round(rng.uniform(20, 1500), 2)
            biz_id = rng.choice(BUSINESS_GROUPS)

            roll = rng.random()
            if roll < 0.03:
                amount = None  # NULL amount
            elif roll < 0.05:
                amount = round(-rng.uniform(0, 100), 2)  # abnormal amount
            elif roll < 0.08:
                trans_date = opening - timedelta(days=rng.randint(1, 60))  # before opening

            row = {
                "trans_date": pd.Timestamp(trans_date),
                "store_key": store["store_key"],
                "store_id": store["store_id"],
                "amount": amount,
                "biz_id": biz_id,
            }
            rows.append(row)
            if rng.random() < 0.03:
                rows.append(dict(row))  # duplicate record

        sales_df = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df
