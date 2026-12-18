"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames that mimic the source systems described in the PRD:
the store dimension table, the sales detail table and the warehouse information table.
"""

from datetime import datetime

import numpy as np
import pandas as pd

BRAND_NAMES = ["Luxora", "Aurelle", "Maison Verde", "Noble Edge", "Crestline", "Velvet Oak"]
ORG_PATHS = [
    "Group/East/Shanghai",
    "Group/West/Chengdu",
    "Group/North/Beijing",
    "Group/South/Shenzhen",
]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise"]
QUALIFYING_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
NUM_BUSINESS_GROUPS = 5

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["store_key", "store_id", "biz_id", "trans_date", "amount"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must not be negative")

        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores, today):
        rng = self._rng
        rows = []
        for i in range(num_stores):
            # Cycle through private domain types so that qualifying stores always exist.
            domain = PRIVATE_DOMAIN_TYPES[i % 3]
            value_type = "High Value" if i % 3 != 2 else "Standard Value"
            # Some stores get an empty brand to exercise the missing-value handling.
            brand = None if i % 4 == 3 else BRAND_NAMES[int(rng.integers(len(BRAND_NAMES)))]
            org_path = ORG_PATHS[int(rng.integers(len(ORG_PATHS)))]
            span_days = int(rng.integers(365, 365 * 4))
            opening_date = today - pd.Timedelta(days=span_days)
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening_date,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    def _generate_warehouses(self):
        rows = [
            {"biz_id": f"BIZ{k:03d}", "git_repo": f"warehouse-{k:02d}-retail-repo"}
            for k in range(1, NUM_BUSINESS_GROUPS + 1)
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, num_sales, today):
        rng = self._rng
        qualifying = store_df.index[
            (store_df["a_value_type"] == "High Value")
            & (store_df["private_domain_type"].isin(QUALIFYING_DOMAIN_TYPES))
        ].tolist()
        num_stores = len(store_df)

        rows = []
        for j in range(num_sales):
            if qualifying and j < 2 * len(qualifying):
                s_idx = qualifying[j % len(qualifying)]
            else:
                s_idx = int(rng.integers(num_stores))
            store = store_df.iloc[s_idx]
            span = max(1, (today - store["opening_date"]).days)
            trans_date = store["opening_date"] + pd.Timedelta(days=int(rng.integers(0, span)))
            rows.append(
                {
                    "store_key": store["store_key"],
                    "store_id": store["store_id"],
                    "biz_id": f"BIZ{int(rng.integers(1, NUM_BUSINESS_GROUPS + 1)):03d}",
                    "trans_date": trans_date,
                    "amount": round(float(rng.uniform(10, 5000)), 2),
                }
            )

        sales_df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        sales_df["amount"] = sales_df["amount"].astype(object)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])

        if num_sales >= 10:
            sales_df = self._inject_quality_issues(sales_df, store_df)
        return sales_df.reset_index(drop=True)

    def _inject_quality_issues(self, sales_df, store_df):
        """Inject NULL amounts, negative amounts, pre-opening dates and duplicate rows."""
        rng = self._rng
        n = len(sales_df)
        perm = rng.permutation(n)
        n_null = max(1, round(0.03 * n))
        n_neg = max(1, round(0.02 * n))
        n_old = max(1, round(0.02 * n))
        n_dup = max(1, round(0.03 * n))

        pos = 0
        null_idx = perm[pos:pos + n_null]
        pos += n_null
        neg_idx = perm[pos:pos + n_neg]
        pos += n_neg
        old_idx = perm[pos:pos + n_old]
        pos += n_old
        dup_idx = perm[pos:pos + n_dup]

        sales_df.loc[null_idx, "amount"] = None
        for i in neg_idx:
            sales_df.loc[i, "amount"] = -round(float(rng.uniform(1, 500)), 2)

        openings = store_df.set_index("store_key")["opening_date"]
        for i in old_idx:
            opening = openings.loc[sales_df.loc[i, "store_key"]]
            sales_df.loc[i, "trans_date"] = pd.Timestamp(opening) - pd.Timedelta(days=5)

        dup_rows = sales_df.loc[dup_idx].copy()
        dup_rows["amount"] = [round(float(rng.uniform(10, 5000)), 2) for _ in range(len(dup_rows))]
        sales_df = pd.concat([sales_df, dup_rows], ignore_index=True)
        return sales_df
