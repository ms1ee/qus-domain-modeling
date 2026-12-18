"""Simulated multi-source data generation for high-value retail store analytics."""

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Aurora",
        "Maison Vert",
        "Orion Jewel",
        "Crest Atelier",
        "Nova Couture",
    ]
    ORG_PATHS = [
        "Group/East/Shanghai",
        "Group/North/Beijing",
        "Group/South/Shenzhen",
        "Group/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    A_VALUE_TYPES = ["High Value", "Standard Value", "Low Value"]
    BUSINESS_GROUPS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
    WAREHOUSE_REPOS = [
        "retail-ops-wh-east",
        "retail-ops-wh-north",
        "retail-ops-wh-south",
        "retail-ops-wh-west",
        "retail-ops-wh-central",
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
    SALES_COLUMNS = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        today = pd.Timestamp.now().normalize()
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            store_id = f"S{store_key:05d}"

            # Roughly 15% of brand names are left empty to exercise missing-value handling.
            if self._rng.random() < 0.15:
                brand = None
            else:
                brand = self.BRANDS[i % len(self.BRANDS)]

            org_path = self.ORG_PATHS[i % len(self.ORG_PATHS)]

            # Even-indexed stores are always High Value so the pipeline has eligible data.
            if i % 2 == 0:
                a_value_type = "High Value"
            else:
                a_value_type = str(self._rng.choice(self.A_VALUE_TYPES))

            # Every third store is a franchise partner (filtered out by the processor).
            if i % 3 == 2:
                private_domain_type = "Franchise Partner"
            else:
                private_domain_type = str(
                    self._rng.choice(["Headquarters Direct", "Regional Focus"])
                )

            days_open = int(self._rng.integers(365, 731))
            opening_date = today - pd.Timedelta(days=days_open)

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

        store_df = pd.DataFrame(rows, columns=self.STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_sales(self, store_df, num_sales):
        today = pd.Timestamp.now().normalize()
        num_stores = len(store_df)
        rows = []

        for j in range(num_sales):
            if j < num_stores:
                idx = j
            else:
                idx = int(self._rng.integers(0, num_stores))

            store = store_df.iloc[idx]
            open_date = pd.Timestamp(store["opening_date"])
            span_days = max(0, (today - open_date).days)
            offset = int(self._rng.integers(0, span_days + 1))
            trans_date = open_date + pd.Timedelta(days=offset)
            amount = round(float(self._rng.uniform(50, 3000)), 2)
            biz_id = self.BUSINESS_GROUPS[int(self._rng.integers(0, len(self.BUSINESS_GROUPS)))]

            row = {
                "trans_date": trans_date,
                "store_key": int(store["store_key"]),
                "store_id": store["store_id"],
                "amount": amount,
                "biz_id": biz_id,
            }

            # The first rows (one per store) are kept clean; later rows get dirty data.
            if j >= num_stores:
                r = self._rng.random()
                if r < 0.03:
                    row["amount"] = np.nan  # NULL amount
                elif r < 0.06:
                    row["amount"] = -amount  # abnormal non-positive amount
                elif r < 0.08:
                    row["trans_date"] = open_date - pd.Timedelta(days=int(self._rng.integers(1, 30)))
                elif r < 0.11 and rows:
                    rows.append(dict(rows[-1]))  # exact duplicate record
                    continue

            rows.append(row)

        sales_df = pd.DataFrame(rows, columns=self.SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"])
        return sales_df

    def _generate_warehouses(self):
        rows = [
            {"biz_id": biz, "git_repo": self.WAREHOUSE_REPOS[i % len(self.WAREHOUSE_REPOS)]}
            for i, biz in enumerate(self.BUSINESS_GROUPS)
        ]
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)
