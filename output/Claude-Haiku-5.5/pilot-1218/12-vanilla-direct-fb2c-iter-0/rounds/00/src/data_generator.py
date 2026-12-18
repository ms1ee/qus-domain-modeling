"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier",
        "Maison Orra",
        "Azure Jewel",
        "Velvet Crown",
        "Noble Thread",
    ]
    DOMAINS = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    BIZ_IDS = ["BG01", "BG02", "BG03", "BG04"]
    REGIONS = ["East", "West", "North", "South"]

    def __init__(self):
        self._rng = np.random.default_rng()

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        store_df = self._generate_store_table(num_stores)
        sales_df = self._generate_sales_table(store_df, num_sales)
        warehouse_df = self._generate_warehouse_table()
        return store_df, sales_df, warehouse_df

    def _today(self):
        return pd.Timestamp(datetime.now().date())

    def _generate_store_table(self, num_stores):
        today = self._today()
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            brand = self.BRANDS[i % len(self.BRANDS)]
            if self._rng.random() < 0.1:
                brand = None  # simulate missing brand information
            rows.append(
                {
                    "store_key": store_key,
                    "store_id": f"S{store_key:04d}",
                    "brand_name": brand,
                    "org_path": (
                        f"{self.REGIONS[i % len(self.REGIONS)]}/"
                        f"City-{i % 6 + 1:02d}/Mall-{store_key:03d}"
                    ),
                    "private_domain_type": self.DOMAINS[i % len(self.DOMAINS)],
                    "a_value_type": "High Value" if i % 4 != 3 else "Standard Value",
                    "opening_date": today
                    - pd.Timedelta(days=int(self._rng.integers(800, 1501))),
                }
            )
        df = pd.DataFrame(rows)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_sales_table(self, store_df, num_sales):
        columns = ["sales_id", "trans_date", "store_key", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        today = self._today()
        rng = self._rng
        openings = {
            int(r.store_key): pd.Timestamp(r.opening_date)
            for r in store_df.itertuples(index=False)
        }
        store_keys = store_df["store_key"].to_numpy()

        # Assign stores round-robin (then shuffle) so every store receives sales when possible.
        store_idx = np.arange(num_sales) % len(store_df)
        rng.shuffle(store_idx)

        rows = []
        for s in range(num_sales):
            key = int(store_keys[store_idx[s]])
            opening = openings[key]
            span = max(1, (today - opening).days)
            trans_date = opening + pd.Timedelta(days=int(rng.integers(0, span)))
            rows.append(
                {
                    "sales_id": s + 1,
                    "trans_date": trans_date,
                    "store_key": key,
                    "amount": round(float(rng.uniform(500, 5000)), 2),
                    "biz_id": str(rng.choice(self.BIZ_IDS)),
                }
            )

        # Inject realistic data quality problems for the cleansing stage.
        perm = rng.permutation(num_sales)
        k = num_sales // 20
        if k > 0:
            for j in perm[:k]:  # NULL amounts
                rows[j]["amount"] = None
            for j in perm[k : 2 * k]:  # non-positive amounts
                rows[j]["amount"] = float(rng.choice([0.0, -round(float(rng.uniform(1, 500)), 2)]))
            for j in perm[2 * k : 3 * k]:  # transactions before store opening
                key = rows[j]["store_key"]
                rows[j]["trans_date"] = openings[key] - pd.Timedelta(days=10)
            for j in range(k):  # duplicates of composite key (biz_id, trans_date, store)
                src = rows[perm[j]]
                dst = rows[perm[3 * k + j]]
                dst["store_key"] = src["store_key"]
                dst["biz_id"] = src["biz_id"]
                dst["trans_date"] = src["trans_date"]

        sales_df = pd.DataFrame(rows, columns=columns)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df

    def _generate_warehouse_table(self):
        rows = []
        for i, biz_id in enumerate(self.BIZ_IDS):
            region = self.REGIONS[i % len(self.REGIONS)].lower()
            rows.append({"biz_id": biz_id, "git_repo": f"wh-{region}-{i + 1:02d}"})
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])
