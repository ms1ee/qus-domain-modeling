"""Simulated data generator for high-value retail brand store operations analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    HIGH_VALUE = "High Value"
    STANDARD_VALUE = "Standard Value"

    BRAND_NAMES = [
        "Luxe Atelier",
        "Aurora Jewelry",
        "Maison Lumiere",
        "Velvet Timepiece",
        "Crest Couture",
    ]
    # The first three private domain types are the "relevant" types used for filtering.
    PRIVATE_DOMAIN_TYPES = [
        "WeChat Mini Program",
        "Enterprise WeChat",
        "Community Group",
        "Official Account",
        "Live Streaming Room",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
    GIT_REPOS = ["wh-east-01", "wh-north-02", "wh-south-03", "wh-west-04", "wh-central-05"]

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")
        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(int(num_stores), today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, int(num_sales), today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, n, today):
        rng = self._rng
        keys = np.arange(1, n + 1)

        high = rng.random(n) < 0.6
        high[0] = True  # guarantee at least one high-value store

        relevant_types = self.PRIVATE_DOMAIN_TYPES[:3]
        domain = [
            self.PRIVATE_DOMAIN_TYPES[i]
            for i in rng.integers(0, len(self.PRIVATE_DOMAIN_TYPES), n)
        ]
        for i in range(n):
            if high[i] and rng.random() < 0.7:
                domain[i] = relevant_types[int(rng.integers(0, len(relevant_types)))]
        domain[0] = relevant_types[0]  # guarantee at least one relevant store

        brand = [self.BRAND_NAMES[i] for i in rng.integers(0, len(self.BRAND_NAMES), n)]
        blank = rng.random(n) < 0.1
        brand = ["" if blank[i] else brand[i] for i in range(n)]

        org = [self.ORG_PATHS[i] for i in rng.integers(0, len(self.ORG_PATHS), n)]

        offsets = rng.integers(365, 1500, n)
        openings = [today - pd.Timedelta(days=int(d)) for d in offsets]

        value_type = np.where(high, self.HIGH_VALUE, self.STANDARD_VALUE)

        return pd.DataFrame(
            {
                "store_key": keys.astype(int),
                "store_id": [f"ST{k:05d}" for k in keys],
                "brand_name": brand,
                "org_path": org,
                "private_domain_type": domain,
                "a_value_type": value_type,
                "opening_date": pd.to_datetime(openings),
            }
        )

    # --------------------------------------------------------------- warehouse
    def _generate_warehouses(self):
        return pd.DataFrame(
            {"biz_id": list(self.BIZ_IDS), "git_repo": list(self.GIT_REPOS)}
        )

    # ------------------------------------------------------------------- sales
    def _generate_sales(self, store_df, num_sales, today):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        rng = self._rng
        records = []
        store_indices = rng.integers(0, len(store_df), num_sales)
        for i in store_indices:
            key = int(store_df["store_key"].iloc[i])
            opening = store_df["opening_date"].iloc[i]
            span = max((today - opening).days, 0)
            trans = opening + pd.Timedelta(days=int(rng.integers(0, span + 1)))
            amount = round(float(rng.uniform(20, 2000)), 2)

            r = rng.random()
            if r < 0.03:
                amount = None  # NULL amount
            elif r < 0.05:
                amount = -amount  # abnormal non-positive amount
            elif r < 0.07:
                trans = opening - pd.Timedelta(days=int(rng.integers(1, 30)))  # before opening

            biz = self.BIZ_IDS[int(rng.integers(0, len(self.BIZ_IDS)))]
            records.append(
                {"trans_date": trans, "store_key": key, "amount": amount, "biz_id": biz}
            )

        # Inject some duplicate transactions (same biz_id + trans_date + store) to exercise dedup.
        base = list(records)
        for rec in base:
            if rng.random() < 0.03 and rec["amount"] is not None:
                dup = dict(rec)
                dup["amount"] = round(float(rng.uniform(20, 2000)), 2)
                records.append(dup)

        sales_df = pd.DataFrame(records, columns=columns)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df.reset_index(drop=True)
