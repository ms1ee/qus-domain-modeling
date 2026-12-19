"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "LuxeCraft",
        "Aurora Jewels",
        "Maison Verde",
        "Nova Apparel",
        "Silk & Stone",
        "Pearl Atelier",
        "Oriel Watches",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "WeChat Mini Program",
        "Official Account",
        "Community Group",
        "Member App",
    ]
    WAREHOUSE_COUNT = 5
    BASE_OPENING_DATE = pd.Timestamp("2020-01-01")
    OPENING_DATE_SPAN_DAYS = 730
    END_DATE = pd.Timestamp("2024-12-31")

    def __init__(self):
        self.rng = np.random.default_rng()

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_store_table(int(num_stores))
        warehouse_df = self._generate_warehouse_table()
        sales_df = self._generate_sales_table(store_df, warehouse_df, int(num_sales))
        return store_df, sales_df, warehouse_df

    def _generate_store_table(self, num_stores):
        rows = []
        for i in range(num_stores):
            brand = self.BRANDS[i % len(self.BRANDS)]
            if i % 7 == 3:
                # simulate missing brand names for cleansing
                brand = None
            a_value_type = "High Value" if i % 2 == 0 else "Normal Value"
            offset = int(self.rng.integers(0, self.OPENING_DATE_SPAN_DAYS))
            opening_date = self.BASE_OPENING_DATE + pd.Timedelta(days=offset)
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"ST{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self.ORG_PATHS[int(self.rng.integers(0, len(self.ORG_PATHS)))],
                    "private_domain_type": self.PRIVATE_DOMAIN_TYPES[
                        int(self.rng.integers(0, len(self.PRIVATE_DOMAIN_TYPES)))
                    ],
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
                }
            )
        store_df = pd.DataFrame(
            rows,
            columns=[
                "store_key",
                "store_id",
                "brand_name",
                "org_path",
                "private_domain_type",
                "a_value_type",
                "opening_date",
            ],
        )
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_warehouse_table(self):
        rows = []
        for i in range(self.WAREHOUSE_COUNT):
            rows.append(
                {
                    "biz_id": f"B{i + 1:03d}",
                    "git_repo": f"WH-{i + 1:03d}-REPO",
                }
            )
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_sales_table(self, store_df, warehouse_df, num_sales):
        biz_ids = warehouse_df["biz_id"].tolist()
        rows = []
        for k in range(num_sales):
            # the first num_stores records are clean and cover each store once
            if k < len(store_df):
                store = store_df.iloc[k]
                clean = True
            else:
                store = store_df.iloc[int(self.rng.integers(0, len(store_df)))]
                clean = False

            opening = pd.Timestamp(store["opening_date"])
            if not clean and self.rng.random() < 0.02:
                # abnormal: transaction earlier than store opening date
                trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 60)))
            else:
                span = max((self.END_DATE - opening).days, 1)
                trans_date = opening + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))

            biz_id = biz_ids[int(self.rng.integers(0, len(biz_ids)))]
            amount = round(float(self.rng.uniform(50.0, 5000.0)), 2)

            if not clean:
                r = self.rng.random()
                if r < 0.03:
                    amount = None  # NULL amount
                elif r < 0.05:
                    amount = 0.0 if self.rng.random() < 0.5 else -abs(amount)  # invalid amount

            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": store["store_key"],
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

        sales_df = pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df
