"""Simulated multi-source data generation for high-value store analytics."""

import numpy as np
import pandas as pd

from data_processor import RELEVANT_PRIVATE_DOMAIN_TYPES, HIGH_VALUE_TYPE


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRAND_NAMES = [
        "Luxe Atelier",
        "Aurora Jewels",
        "Velvet Home",
        "Noble Timepiece",
        "Crest Leather",
        "Lumina Beauty",
    ]
    OTHER_DOMAIN_TYPES = ["Public Domain", "Partner Channel"]
    OTHER_VALUE_TYPES = ["Mass Value", "Standard Value"]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def _choice(self, seq):
        return seq[int(self.rng.integers(len(seq)))]

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        today = pd.Timestamp.now().normalize()
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(num_sales, store_df, today)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            # The first store is always a relevant high-value store so that the
            # processed output is never empty.
            relevant = True if i == 0 else bool(self.rng.random() < 0.8)
            domain = self._choice(RELEVANT_PRIVATE_DOMAIN_TYPES) if relevant \
                else self._choice(self.OTHER_DOMAIN_TYPES)
            high = True if i == 0 else bool(self.rng.random() < 0.6)
            value_type = HIGH_VALUE_TYPE if high else self._choice(self.OTHER_VALUE_TYPES)

            roll = self.rng.random()
            if roll < 0.08:
                brand = None
            elif roll < 0.12:
                brand = ""
            else:
                brand = self._choice(self.BRAND_NAMES)

            org_path = (
                f"Region-{int(self.rng.integers(1, 4))}"
                f"/City-{int(self.rng.integers(1, 8))}"
                f"/Dept-{int(self.rng.integers(1, 6))}"
            )
            opening = today - pd.Timedelta(days=int(self.rng.integers(365 * 4, 365 * 5)))

            rows.append({
                "store_key": store_key,
                "store_id": f"S{store_key:04d}",
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": domain,
                "a_value_type": value_type,
                "opening_date": opening,
            })

        return pd.DataFrame(rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])

    def _generate_sales(self, num_sales, store_df, today):
        n_stores = len(store_df)
        store_keys = store_df["store_key"].to_numpy()
        openings = pd.to_datetime(store_df["opening_date"]).to_numpy()
        target = (
            (store_df["a_value_type"].astype(str) == HIGH_VALUE_TYPE)
            & store_df["private_domain_type"].astype(str).isin(RELEVANT_PRIVATE_DOMAIN_TYPES)
        ).to_numpy()

        rows = []
        for j in range(num_sales):
            # Ensure every store receives transactions when possible
            idx = j if j < n_stores else int(self.rng.integers(n_stores))
            opening = pd.Timestamp(openings[idx])
            # The first transaction of each relevant high-value store is always valid,
            # so the analytics output is never empty for such stores.
            guaranteed = j < n_stores and bool(target[idx])

            if not guaranteed and self.rng.random() < 0.05:
                # Outlier: transaction before the store opening date
                trans = opening - pd.Timedelta(days=int(self.rng.integers(1, 101)))
            else:
                trans = today - pd.Timedelta(days=int(self.rng.integers(0, 365 * 3)))

            r = self.rng.random()
            if guaranteed or r >= 0.06:
                amount = round(float(self.rng.uniform(50, 2000)), 2)
            elif r < 0.03:
                amount = np.nan  # NULL amount
            else:
                amount = -round(float(self.rng.uniform(1, 100)), 2)  # abnormal amount

            rows.append({
                "trans_date": trans,
                "store_key": int(store_keys[idx]),
                "amount": amount,
                "biz_id": self._choice(self.BIZ_IDS),
            })

        # Inject duplicate records to exercise deduplication
        if rows:
            dup_count = max(1, int(0.05 * len(rows)))
            for _ in range(dup_count):
                rows.append(dict(rows[int(self.rng.integers(len(rows)))]))

        sales_df = pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = sales_df["amount"].astype(float)
        sales_df = sales_df.sample(frac=1.0, random_state=int(self.rng.integers(1 << 31)))
        return sales_df.reset_index(drop=True)

    def _generate_warehouses(self):
        return pd.DataFrame({
            "biz_id": list(self.BIZ_IDS),
            "git_repo": [f"warehouse-{b.lower()}" for b in self.BIZ_IDS],
        })
