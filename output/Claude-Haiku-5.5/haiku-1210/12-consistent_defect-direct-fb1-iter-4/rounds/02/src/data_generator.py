"""Simulated multi-source data generator for the store operations analytics tool."""

from datetime import datetime

import numpy as np
import pandas as pd


BRAND_NAMES = [
    "Aurora Atelier",
    "Lumen Jewelers",
    "Velvet Oak",
    "Crest and Co",
    "Nova Luxe",
    "Maison Verde",
    "Solstice Watch",
    "Ember Leather",
]

ORG_PATHS = [
    "Group/East China/Shanghai/Flagship",
    "Group/North China/Beijing/Central",
    "Group/South China/Shenzhen/Mall",
    "Group/West China/Chengdu/Plaza",
]

PRIVATE_DOMAIN_TYPES = [
    "Headquarters Direct",
    "Regional Focus",
    "Franchise Partner",
]

BUSINESS_GROUPS = ["BG001", "BG002", "BG003", "BG004", "BG005"]

WAREHOUSE_REPOS = [
    "wh-shanghai-01",
    "wh-beijing-02",
    "wh-shenzhen-03",
    "wh-chengdu-04",
    "wh-hangzhou-05",
]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        today = pd.Timestamp(datetime.now().date())

        store_df = self._generate_store_table(num_stores, today)
        warehouse_df = self._generate_warehouse_table()
        sales_df = self._generate_sales_table(store_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _generate_store_table(self, n, today):
        rows = []
        for i in range(n):
            if i < 2:
                # Guarantee at least two qualifying high-value stores.
                a_value = "High"
                domain = PRIVATE_DOMAIN_TYPES[i]
            else:
                a_value = "High" if self.rng.random() < 0.7 else "Low"
                domain = PRIVATE_DOMAIN_TYPES[int(self.rng.integers(len(PRIVATE_DOMAIN_TYPES)))]

            # A small share of brand names is missing to exercise cleansing.
            if self.rng.random() < 0.05:
                brand = None
            else:
                brand = BRAND_NAMES[int(self.rng.integers(len(BRAND_NAMES)))]

            org = ORG_PATHS[int(self.rng.integers(len(ORG_PATHS)))]
            opening = today - pd.Timedelta(days=int(self.rng.integers(400, 1000)))

            rows.append(
                {
                    "store_key": 1000 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org,
                    "private_domain_type": domain,
                    "a_value_type": a_value,
                    "opening_date": opening,
                }
            )

        df = pd.DataFrame(rows)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouse_table(self):
        return pd.DataFrame(
            {
                "biz_id": BUSINESS_GROUPS,
                "git_repo": WAREHOUSE_REPOS,
            }
        )

    def _generate_sales_table(self, store_df, num_sales, today):
        keys = store_df["store_key"].tolist()
        openings = dict(zip(store_df["store_key"], pd.to_datetime(store_df["opening_date"])))

        rows = []
        for j in range(num_sales):
            # First pass gives every store at least one sale when possible.
            if j < len(keys):
                sk = keys[j]
            else:
                sk = keys[int(self.rng.integers(len(keys)))]

            opening = pd.Timestamp(openings[sk])
            span = max((today - opening).days, 1)
            # Offsets below zero create transactions before the opening date (outliers).
            offset = int(self.rng.integers(-30, span))
            trans_date = opening + pd.Timedelta(days=offset)

            r = self.rng.random()
            if r < 0.03:
                amount = np.nan
            elif r < 0.06:
                amount = -round(float(self.rng.uniform(1, 500)), 2)
            elif r < 0.08:
                amount = 0.0
            else:
                amount = round(float(self.rng.lognormal(6.0, 0.6)), 2)

            biz_id = BUSINESS_GROUPS[int(self.rng.integers(len(BUSINESS_GROUPS)))]

            row = {
                "trans_date": trans_date,
                "store_key": sk,
                "amount": amount,
                "biz_id": biz_id,
            }
            # Occasionally repeat the previous record to exercise deduplication.
            if rows and self.rng.random() < 0.04:
                row = dict(rows[-1])
            rows.append(row)

        df = pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
