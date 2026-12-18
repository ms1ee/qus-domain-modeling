"""Simulated multi-source data generator for high-value store operations analytics."""
import random
from datetime import datetime, timedelta

import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Aurora Jewels",
        "Velvet Timepiece",
        "Noble Leather",
        "Maison Verre",
        "Crest Cosmetics",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai/Flagship",
        "HQ/East/Hangzhou/Mall",
        "HQ/North/Beijing/Central",
        "HQ/South/Shenzhen/Plaza",
        "HQ/West/Chengdu/Center",
        "HQ/South/Guangzhou/Outlet",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "Membership App",
    ]
    NON_HIGH_VALUE_TYPES = ["Normal Value", "Low Value"]
    WAREHOUSE_BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]
    WAREHOUSE_CODES = ["WH-SH-01", "WH-HZ-02", "WH-BJ-03", "WH-SZ-04", "WH-CD-05"]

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
        self._random = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        now = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

        store_rows = []
        for i in range(num_stores):
            opening = now - timedelta(days=self._random.randint(730, 1825))
            brand = None if self._random.random() < 0.05 else self._random.choice(self.BRANDS)
            # Roughly half of the stores are High Value; store 0 is always High Value.
            a_value_type = "High Value" if i % 2 == 0 else self._random.choice(self.NON_HIGH_VALUE_TYPES)
            store_rows.append(
                {
                    "store_key": i + 1,
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": self._random.choice(self.ORG_PATHS),
                    "private_domain_type": self._random.choice(self.PRIVATE_DOMAIN_TYPES),
                    "a_value_type": a_value_type,
                    "opening_date": opening,
                }
            )
        store_df = pd.DataFrame(store_rows, columns=self.STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])

        sales_rows = []
        for j in range(num_sales):
            s_idx = j if j < num_stores else self._random.randrange(num_stores)
            store = store_rows[s_idx]
            opening = store["opening_date"]
            span = max(1, (now - opening).days)
            trans = opening + timedelta(days=self._random.randint(0, span))
            amount = round(self._random.uniform(20, 5000), 2)
            biz_id = self._random.choice(self.WAREHOUSE_BIZ_IDS)

            # Inject dirty records for cleansing: NULL / non-positive amounts and early dates.
            r = self._random.random()
            if r < 0.03:
                amount = None
            elif r < 0.05:
                amount = round(-self._random.uniform(0, 100), 2) if self._random.random() < 0.5 else 0.0
            elif r < 0.08:
                trans = opening - timedelta(days=self._random.randint(1, 30))

            sales_rows.append(
                {
                    "trans_date": trans,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

        # Inject duplicate records (same biz_id + trans_date + store) for deduplication.
        dup_count = int(len(sales_rows) * 0.03)
        for _ in range(dup_count):
            src = self._random.choice(sales_rows)
            dup = dict(src)
            dup["amount"] = round(self._random.uniform(20, 5000), 2)
            sales_rows.append(dup)

        sales_df = pd.DataFrame(sales_rows, columns=self.SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        sales_df = sales_df.sample(frac=1, random_state=42).reset_index(drop=True)

        warehouse_df = pd.DataFrame(
            {"biz_id": self.WAREHOUSE_BIZ_IDS, "git_repo": self.WAREHOUSE_CODES},
            columns=self.WAREHOUSE_COLUMNS,
        )

        return store_df, sales_df, warehouse_df
