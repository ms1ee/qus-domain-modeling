"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd


BRAND_NAMES = [
    "Aurora Luxe",
    "Maison Verde",
    "Crest & Co",
    "Nova Atelier",
    "Lumen Jewels",
    "Oakline Home",
]
ORG_REGIONS = ["East China", "South China", "North China", "West China"]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
VALUE_TYPE_PROBS = [0.35, 0.40, 0.25]
WAREHOUSES = {
    "BIZ001": "wh-east-01",
    "BIZ002": "wh-west-01",
    "BIZ003": "wh-north-02",
    "BIZ004": "wh-south-02",
    "BIZ005": "wh-central-03",
}
NOISE_RATE = 0.03
HISTORY_DAYS = 730


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)
        self.today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    def _pick(self, seq, p=None):
        return seq[int(self.rng.choice(len(seq), p=p))]

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, int(num_sales))
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        rows = []
        for i in range(num_stores):
            if i == 0:
                value_type, domain = "High Value", "Headquarters Direct"
            elif i == 1:
                value_type, domain = "High Value", "Regional Focus"
            else:
                value_type = self._pick(VALUE_TYPES, p=VALUE_TYPE_PROBS)
                domain = self._pick(PRIVATE_DOMAIN_TYPES)
            brand = self._pick(BRAND_NAMES) if self.rng.random() > 0.1 else None
            region = self._pick(ORG_REGIONS)
            city = int(self.rng.integers(1, 6))
            opening = self.today - timedelta(days=int(self.rng.integers(365, 365 * 5)))
            rows.append({
                "store_key": f"SK{i + 1:05d}",
                "store_id": f"S{i + 1:04d}",
                "brand_name": brand,
                "org_path": f"{region}/City {city}/Store {i + 1:03d}",
                "private_domain_type": domain,
                "a_value_type": value_type,
                "opening_date": pd.Timestamp(opening),
            })
        return pd.DataFrame(rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])

    def _generate_warehouses(self):
        rows = [{"biz_id": biz, "git_repo": repo} for biz, repo in WAREHOUSES.items()]
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_sales(self, store_df, num_sales):
        columns = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
        if store_df.empty or num_sales <= 0:
            return pd.DataFrame(columns=columns)

        high_mask = store_df["a_value_type"].eq("High Value").to_numpy()
        weights = np.where(high_mask, 3.0, 1.0)
        weights = weights / weights.sum()
        store_idx = self.rng.choice(len(store_df), size=num_sales, p=weights)
        biz_ids = list(WAREHOUSES.keys())

        rows = []
        for si in store_idx:
            store = store_df.iloc[int(si)]
            opening = pd.Timestamp(store["opening_date"]).to_pydatetime()
            start = max(opening, self.today - timedelta(days=HISTORY_DAYS))
            end = self.today - timedelta(days=1)
            span = max((end - start).days, 0)
            trans_date = start + timedelta(days=int(self.rng.integers(0, span + 1)))
            amount = round(float(self.rng.uniform(50, 5000)), 2)
            rows.append({
                "trans_date": trans_date,
                "store_key": store["store_key"],
                "store_id": store["store_id"],
                "amount": amount,
                "biz_id": self._pick(biz_ids),
                "_opening": opening,
            })

        # Inject simulated data-quality problems
        for row in rows:
            if self.rng.random() < NOISE_RATE:
                kind = int(self.rng.integers(0, 3))
                if kind == 0:
                    row["amount"] = None  # NULL amount
                elif kind == 1:
                    row["amount"] = -round(float(self.rng.uniform(0, 100)), 2)  # abnormal amount
                else:
                    row["trans_date"] = row["_opening"] - timedelta(days=int(self.rng.integers(1, 30)))

        # Inject duplicates of existing records
        num_dups = int(round(num_sales * NOISE_RATE))
        for _ in range(num_dups):
            src = rows[int(self.rng.integers(0, len(rows)))]
            rows.append(dict(src))

        for row in rows:
            row.pop("_opening", None)

        sales_df = pd.DataFrame(rows, columns=columns)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df.reset_index(drop=True)
