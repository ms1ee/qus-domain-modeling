"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    HIGH_VALUE = "High Value"
    NORMAL_VALUE = "Normal Value"
    DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    BRANDS = ["Aurora Luxe", "Maison Verde", "Solstice Atelier", "Crescent Living", "Nova Prime"]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    NUM_BIZ_GROUPS = 4

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        today = pd.Timestamp(datetime.now().date())
        rows = []
        for i in range(num_stores):
            store_key = f"SK{i + 1:05d}"
            store_id = f"S{i + 1:04d}"
            brand = str(self.rng.choice(self.BRANDS))
            # Some brand names are intentionally missing to exercise cleansing.
            if i % 5 == 4:
                brand = None
            org_path = str(self.rng.choice(self.ORG_PATHS))
            if i == 0:
                domain = self.DOMAIN_TYPES[0]
                a_value = self.HIGH_VALUE
            else:
                domain = str(self.rng.choice(self.DOMAIN_TYPES))
                a_value = self.HIGH_VALUE if self.rng.random() < 0.8 else self.NORMAL_VALUE
            opening_offset = int(self.rng.integers(400, 1800))
            opening = today - timedelta(days=opening_offset)
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": store_id,
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain,
                    "a_value_type": a_value,
                    "opening_date": pd.Timestamp(opening),
                }
            )
        df = pd.DataFrame(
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
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self):
        rows = []
        for i in range(1, self.NUM_BIZ_GROUPS + 1):
            rows.append(
                {
                    "biz_id": f"BG{i:03d}",
                    "git_repo": f"git-warehouse-{i:02d}",
                }
            )
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        today = pd.Timestamp(datetime.now().date())
        stores = store_df.to_dict("records")
        biz_ids = warehouse_df["biz_id"].tolist()
        rows = []
        while len(rows) < num_sales:
            n_rows = len(rows)
            if n_rows < len(stores):
                store = stores[n_rows]
            else:
                store = stores[int(self.rng.integers(len(stores)))]
            opening = pd.Timestamp(store["opening_date"])
            span = max((today - opening).days, 1)
            offset = int(self.rng.integers(0, span))
            trans_date = opening + timedelta(days=offset)
            amount = round(float(self.rng.uniform(50.0, 5000.0)), 2)
            biz_id = str(biz_ids[int(self.rng.integers(len(biz_ids)))])

            r = self.rng.random()
            if r < 0.03:
                amount = np.nan  # NULL amount
            elif r < 0.06:
                amount = -amount if self.rng.random() < 0.5 else 0.0  # invalid amount
            elif r < 0.09:
                trans_date = opening - timedelta(days=int(self.rng.integers(1, 30)))  # before opening

            row = {
                "trans_date": pd.Timestamp(trans_date),
                "store_key": store["store_key"],
                "amount": amount,
                "biz_id": biz_id,
            }
            rows.append(row)

            # Occasionally add a duplicate of the previous record (same composite key).
            if self.rng.random() < 0.03 and len(rows) < num_sales:
                rows.append(dict(row))

        df = pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df
