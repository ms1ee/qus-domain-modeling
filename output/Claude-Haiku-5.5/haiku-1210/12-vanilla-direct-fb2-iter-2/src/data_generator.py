"""Simulated multi-source data generator for high-value store analytics."""

import numpy as np
import pandas as pd


BRANDS = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Maison Verde",
    "Crest Watches",
    "Velvet Orchid",
]
ORG_PATHS = [
    "East China/Shanghai/Region-01",
    "East China/Hangzhou/Region-02",
    "North China/Beijing/Region-03",
    "South China/Shenzhen/Region-04",
    "West China/Chengdu/Region-05",
]
PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
VALUE_TYPES = ["High Value", "Mid Value", "Low Value"]
VALUE_TYPE_PROBS = [0.4, 0.35, 0.25]
BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004"]
GIT_REPOS = ["wh-east-01", "wh-west-02", "wh-north-03", "wh-south-04"]

OPENING_RANGE_START = pd.Timestamp("2019-01-01")
OPENING_RANGE_DAYS = 365 * 3
DATA_START = pd.Timestamp("2022-01-01")
DATA_END = pd.Timestamp("2024-12-31")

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
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(1, int(num_stores))
        num_sales = max(1, int(num_sales))
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales)
        warehouse_df = self._generate_warehouse()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ helpers
    def _pick(self, seq, probs=None):
        idx = int(self.rng.choice(len(seq), p=probs))
        return seq[idx]

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, num_stores):
        rows = []
        for i in range(num_stores):
            if i == 0:
                # Guarantee at least one store that passes the High Value filter.
                value_type = "High Value"
                domain = "Headquarters Direct"
            else:
                value_type = self._pick(VALUE_TYPES, VALUE_TYPE_PROBS)
                domain = self._pick(PRIVATE_DOMAIN_TYPES)
            brand = self._pick(BRANDS)
            # Simulate missing brand names for cleansing.
            if self.rng.random() < 0.1:
                brand = None
            opening = OPENING_RANGE_START + pd.Timedelta(
                days=int(self.rng.integers(0, OPENING_RANGE_DAYS))
            )
            rows.append(
                {
                    "store_key": i + 1,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self._pick(ORG_PATHS),
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        return pd.DataFrame(rows, columns=STORE_COLUMNS)

    # ------------------------------------------------------------------- sales
    def _make_sale(self, store, corrupt=None):
        opening = pd.Timestamp(store["opening_date"])
        if corrupt == 2:
            # Transaction dated before the store opened (outlier).
            trans = opening - pd.Timedelta(days=int(self.rng.integers(1, 366)))
        else:
            start = max(opening, DATA_START)
            span = max((DATA_END - start).days, 1)
            trans = start + pd.Timedelta(days=int(self.rng.integers(0, span + 1)))
            trans = min(trans, DATA_END)

        if corrupt == 0:
            amount = np.nan  # missing amount
        elif corrupt == 1:
            amount = -round(float(self.rng.uniform(0.0, 100.0)), 2)  # non-positive amount
        else:
            amount = round(float(self.rng.uniform(50.0, 5000.0)), 2)

        return {
            "trans_date": trans,
            "store_key": int(store["store_key"]),
            "amount": amount,
            "biz_id": self._pick(BIZ_IDS),
        }

    def _generate_sales(self, store_df, num_sales):
        n_bad = num_sales // 10 if num_sales >= 10 else 0
        n_dup = num_sales // 20 if num_sales >= 20 else 0
        n_valid = max(1, num_sales - n_bad - n_dup)
        n_stores = len(store_df)

        rows = []
        for i in range(n_valid):
            s_idx = 0 if i == 0 else int(self.rng.integers(n_stores))
            rows.append(self._make_sale(store_df.iloc[s_idx]))

        valid_rows = list(rows)
        # Exact duplicates for deduplication.
        for _ in range(n_dup):
            rows.append(dict(valid_rows[int(self.rng.integers(len(valid_rows)))]))

        # Dirty records: null amounts, non-positive amounts, pre-opening dates.
        for j in range(n_bad):
            s_idx = int(self.rng.integers(n_stores))
            rows.append(self._make_sale(store_df.iloc[s_idx], corrupt=j % 3))

        sales = pd.DataFrame(rows, columns=SALES_COLUMNS)
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["store_key"] = sales["store_key"].astype(int)
        sales["amount"] = sales["amount"].astype(float)
        sales = sales.iloc[self.rng.permutation(len(sales))]
        return sales.reset_index(drop=True)

    # --------------------------------------------------------------- warehouse
    def _generate_warehouse(self):
        return pd.DataFrame(
            {"biz_id": BIZ_IDS, "git_repo": GIT_REPOS},
            columns=WAREHOUSE_COLUMNS,
        )
