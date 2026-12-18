"""Simulated multi-source data generator for high-value store analytics.

Produces three pandas DataFrames:
  * store_df     : store dimension table
  * sales_df     : sales detail table (includes deliberate dirty records for cleansing)
  * warehouse_df : warehouse information table (biz_id -> git_repo)
"""

from datetime import datetime

import numpy as np
import pandas as pd

BRANDS = ["Luxe Avenue", "Maison Prime", "Aurora Jewels", "Velvet Atelier", "Crest Couture"]
REGIONS = ["North", "South", "East", "West"]
PRIVATE_DOMAIN_TYPES = ["WeCom", "Mini Program", "Official Account", "Mixed"]
VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
VALUE_TYPE_PROBS = [0.4, 0.35, 0.25]

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        # Re-seed so repeated calls with the same arguments are reproducible.
        self.rng = np.random.default_rng(self.seed)

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses(max(3, num_stores // 2))
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores):
        rng = self.rng
        start = pd.Timestamp("2018-01-01")
        end = pd.Timestamp("2022-12-31")
        span = (end - start).days

        rows = []
        for i in range(num_stores):
            if i == 0:
                value_type = "High Value"  # guarantee at least one high-value store
            else:
                value_type = VALUE_TYPES[int(rng.choice(len(VALUE_TYPES), p=VALUE_TYPE_PROBS))]

            # ~5% of stores have no brand name (exercises default filling)
            brand = None if rng.random() < 0.05 else BRANDS[int(rng.integers(len(BRANDS)))]
            opening = start + pd.Timedelta(days=int(rng.integers(0, span + 1)))
            region = REGIONS[int(rng.integers(len(REGIONS)))]
            org_path = (
                f"{region}/City-{int(rng.integers(1, 6))}/District-{int(rng.integers(1, 9))}"
            )
            domain_type = PRIVATE_DOMAIN_TYPES[int(rng.integers(len(PRIVATE_DOMAIN_TYPES)))]

            rows.append(
                {
                    "store_key": 1001 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain_type,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_warehouses(self, count):
        rows = [
            {"biz_id": f"B{j + 1:03d}", "git_repo": f"WH-REPO-{j + 1:02d}"} for j in range(count)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        rng = self.rng
        if num_sales <= 0:
            return pd.DataFrame(columns=SALES_COLUMNS)

        today = pd.Timestamp(datetime.now().date())
        keys = store_df["store_key"].to_numpy()
        openings = store_df["opening_date"].tolist()
        hv_pos = [i for i, v in enumerate(store_df["a_value_type"].tolist()) if v == "High Value"]
        all_pos = list(range(len(store_df)))
        biz_ids = warehouse_df["biz_id"].tolist()

        rows = []
        for k in range(num_sales):
            # Alternate between high-value stores (guarantees coverage) and any store
            if hv_pos and k % 2 == 0:
                pos = hv_pos[(k // 2) % len(hv_pos)]
            else:
                pos = all_pos[int(rng.integers(len(all_pos)))]

            opening = openings[pos]
            span = max(1, (today - opening).days)
            trans = opening + pd.Timedelta(days=int(rng.integers(0, span + 1)))
            amount = round(float(rng.uniform(20, 3000)), 2)
            biz = biz_ids[int(rng.integers(len(biz_ids)))]
            rows.append([trans, int(keys[pos]), amount, biz])

        sales = pd.DataFrame(rows, columns=SALES_COLUMNS)
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = sales["amount"].astype(float)

        n = len(sales)
        opening_by_key = {int(k): o for k, o in zip(keys, openings)}

        def pick():
            size = min(n, max(1, int(round(n * 0.05))))
            return rng.choice(n, size=size, replace=False)

        # Dirty record 1: transaction dated before store opening
        for i in pick():
            key = int(sales.at[i, "store_key"])
            sales.at[i, "trans_date"] = opening_by_key[key] - pd.Timedelta(
                days=int(rng.integers(1, 366))
            )

        # Dirty record 2: non-positive amounts
        for i in pick():
            if rng.random() < 0.5:
                sales.at[i, "amount"] = 0.0
            else:
                sales.at[i, "amount"] = -round(float(rng.uniform(1, 500)), 2)

        # Dirty record 3: NULL amounts
        for i in pick():
            sales.at[i, "amount"] = np.nan

        # Dirty record 4: duplicated rows (same biz_id, trans_date, store)
        dup = sales.loc[pick()].copy()
        sales = pd.concat([sales, dup], ignore_index=True)

        sales = sales.sample(frac=1, random_state=self.seed).reset_index(drop=True)
        return sales[SALES_COLUMNS]
