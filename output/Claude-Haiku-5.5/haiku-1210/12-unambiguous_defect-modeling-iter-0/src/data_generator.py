"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames:
  * store_df     - store dimension table
  * sales_df     - sales detail table (with a few injected dirty records)
  * warehouse_df - warehouse information table
"""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    BRANDS = [
        "Luxe Cosmetics",
        "Aurora Jewelry",
        "Velvet Watches",
        "Noble Apparel",
        "Crystal Leather",
    ]
    DOMAIN_TYPES = [
        "Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "Community Group",
        "Short Video Shop",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Guangzhou",
        "HQ/West/Chengdu",
    ]
    MAX_LOOKBACK_DAYS = 540

    STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
    ]
    SALES_COLUMNS = ["trans_date", "store_key", "biz_id", "amount"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 1:
            raise ValueError("num_sales must be at least 1")

        now = pd.Timestamp(datetime.now()).normalize()
        warehouse_df = self._generate_warehouses(num_stores)
        store_df = self._generate_stores(num_stores, now)
        sales_df = self._generate_sales(num_stores, num_sales, store_df, warehouse_df, now)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    def _generate_warehouses(self, num_stores):
        count = max(2, min(5, num_stores))
        rows = []
        for i in range(count):
            rows.append(
                {
                    "biz_id": f"BIZ{i + 1:03d}",
                    "git_repo": f"wh-repo-{i + 1:02d}",
                }
            )
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def _generate_stores(self, num_stores, now):
        rows = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one relevant high-value store.
                value_type = "High Value"
                domain = "Mini Program"
            else:
                value_type = "High Value" if self.rng.random() < 0.7 else "Standard Value"
                domain = self.DOMAIN_TYPES[int(self.rng.integers(len(self.DOMAIN_TYPES)))]

            if i > 0 and self.rng.random() < 0.1:
                brand = None  # simulated missing brand
            else:
                brand = self.BRANDS[int(self.rng.integers(len(self.BRANDS)))]

            org = self.ORG_PATHS[int(self.rng.integers(len(self.ORG_PATHS)))]
            opening = now - timedelta(days=int(self.rng.integers(400, 1500)))

            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org,
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=self.STORE_COLUMNS)

    def _generate_sales(self, num_stores, num_sales, store_df, warehouse_df, now):
        biz_ids = warehouse_df["biz_id"].tolist()
        lookback_start = now - timedelta(days=self.MAX_LOOKBACK_DAYS)
        rows = []
        for j in range(num_sales):
            if j < num_stores:
                s_idx = j
            else:
                s_idx = int(self.rng.integers(num_stores))
            store = store_df.iloc[s_idx]
            opening = pd.Timestamp(store["opening_date"])
            start = max(opening, lookback_start)
            span_days = max((now - start).days, 0)
            offset = int(self.rng.integers(0, span_days + 1))
            trans_date = start + timedelta(days=offset)
            amount = round(float(self.rng.uniform(100, 8000)), 2)
            biz_id = biz_ids[int(self.rng.integers(len(biz_ids)))]

            r = self.rng.random()
            if r < 0.04:
                # non-positive amount outlier
                amount = -amount if self.rng.random() < 0.5 else 0.0
            elif r < 0.07:
                # transaction before store opening
                trans_date = opening - timedelta(days=int(self.rng.integers(1, 60)))
            elif r < 0.10:
                # missing amount
                amount = float("nan")

            rows.append(
                {
                    "trans_date": pd.Timestamp(trans_date),
                    "store_key": store["store_key"],
                    "biz_id": biz_id,
                    "amount": amount,
                }
            )

        # Inject duplicate records (same biz_id + trans_date + store) with other amounts.
        n_dup = int(round(0.03 * len(rows)))
        for _ in range(n_dup):
            src = rows[int(self.rng.integers(len(rows)))]
            dup = dict(src)
            if not pd.isna(dup["amount"]):
                dup["amount"] = round(abs(float(dup["amount"])) * 0.9 + 1.0, 2)
            rows.append(dup)

        return pd.DataFrame(rows, columns=self.SALES_COLUMNS)
