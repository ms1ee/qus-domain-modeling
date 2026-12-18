"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    BRAND_NAMES = ["Aurora Jewels", "Velvet Atelier", "Noble Timepieces", "Lumen Couture", "Crest Leather"]
    ORG_PATHS = [
        "Global/East/Shanghai",
        "Global/East/Hangzhou",
        "Global/North/Beijing",
        "Global/South/Shenzhen",
        "Global/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004"]
    OUTLIER_RATE = 0.03
    DUPLICATE_RATE = 0.05

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, int(num_sales))
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        today = pd.Timestamp.now().normalize()
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            if i % 2 == 0:
                a_value_type = "High"
                private_domain_type = ["Headquarters Direct", "Regional Focus"][(i // 2) % 2]
            else:
                a_value_type = str(self._rng.choice(["Medium", "Low"]))
                private_domain_type = str(self._rng.choice(self.PRIVATE_DOMAIN_TYPES))
            opening_date = today - pd.Timedelta(days=int(self._rng.integers(800, 1500)))
            rows.append({
                "store_key": store_key,
                "store_id": f"S{store_key:04d}",
                "brand_name": self.BRAND_NAMES[i % len(self.BRAND_NAMES)],
                "org_path": self.ORG_PATHS[i % len(self.ORG_PATHS)],
                "private_domain_type": private_domain_type,
                "a_value_type": a_value_type,
                "opening_date": opening_date,
            })
        store_df = pd.DataFrame(rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])
        # Simulate a missing brand name for cleansing
        if num_stores > 1:
            store_df.loc[store_df.index[1], "brand_name"] = None
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    def _generate_warehouses(self):
        rows = [{"biz_id": biz, "git_repo": f"wh-{idx + 1:02d}"} for idx, biz in enumerate(self.BIZ_IDS)]
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_sales(self, store_df, num_sales):
        today = pd.Timestamp.now().normalize()
        columns = ["biz_id", "store_key", "trans_date", "amount"]
        if store_df.empty or num_sales <= 0:
            return pd.DataFrame(columns=columns)

        high_idx = store_df.index[store_df["a_value_type"] == "High"].tolist()
        all_idx = store_df.index.tolist()
        rows = []
        for _ in range(num_sales):
            if high_idx and self._rng.random() < 0.7:
                idx = high_idx[int(self._rng.integers(len(high_idx)))]
            else:
                idx = all_idx[int(self._rng.integers(len(all_idx)))]
            store = store_df.loc[idx]
            opening = pd.Timestamp(store["opening_date"])
            span_days = max(0, (today - opening).days)
            offset = int(self._rng.integers(0, span_days + 1))
            trans_date = opening + timedelta(days=offset)
            amount = round(float(self._rng.uniform(50, 3000)), 2)
            rows.append({
                "biz_id": str(self._rng.choice(self.BIZ_IDS)),
                "store_key": int(store["store_key"]),
                "trans_date": trans_date,
                "amount": amount,
                "_opening": opening,
            })

        # Inject dirty data: NULL amounts, non-positive amounts, pre-opening dates
        for row in rows:
            r = self._rng.random()
            if r < self.OUTLIER_RATE:
                row["amount"] = np.nan
            elif r < 2 * self.OUTLIER_RATE:
                row["amount"] = float(self._rng.choice([0.0, -abs(row["amount"])]))
            elif r < 3 * self.OUTLIER_RATE:
                row["trans_date"] = row["_opening"] - timedelta(days=15)

        # Inject duplicates by overwriting some rows with copies of others,
        # so the total number of rows stays exactly num_sales.
        n = len(rows)
        num_dups = int(round(n * self.DUPLICATE_RATE))
        if n > 1 and num_dups > 0:
            targets = self._rng.choice(n, size=num_dups, replace=False)
            for t in targets:
                src = int(self._rng.integers(n))
                if src == t:
                    src = (src + 1) % n
                src_row = rows[src]
                rows[t] = {
                    "biz_id": src_row["biz_id"],
                    "store_key": src_row["store_key"],
                    "trans_date": src_row["trans_date"],
                    "amount": src_row["amount"],
                    "_opening": src_row["_opening"],
                }

        sales_df = pd.DataFrame(rows)
        sales_df = sales_df.drop(columns=["_opening"])
        sales_df = sales_df.sample(frac=1.0, random_state=42).reset_index(drop=True)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df[columns]
