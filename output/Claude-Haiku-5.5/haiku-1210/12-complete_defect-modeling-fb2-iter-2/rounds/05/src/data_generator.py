"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
  * store_df     : store dimension table
  * sales_df     : sales detail table
  * warehouse_df : warehouse information table

The generator injects a small share of dirty records (missing brand names,
NULL amounts, non-positive amounts, transactions before the store opening
date and duplicated transactions) so that the cleansing logic of the
DataProcessor has something to remove. The first transaction of every store
is always a clean record, so every store that receives a sale has at least
one valid transaction after cleansing.
"""

import numpy as np
import pandas as pd

BRAND_NAMES = [
    "Luxora",
    "Maison Aurelle",
    "Velvet & Co",
    "Crown Atelier",
    "Noble Lane",
    "Azure Grand",
]

ORG_REGIONS = ["East China", "North China", "South China", "West China"]
ORG_CITIES = {
    "East China": ["Shanghai", "Hangzhou", "Nanjing"],
    "North China": ["Beijing", "Tianjin", "Jinan"],
    "South China": ["Shenzhen", "Guangzhou", "Xiamen"],
    "West China": ["Chengdu", "Chongqing", "Xi'an"],
}

PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Official Account",
    "Mobile App",
    "Enterprise WeCom",
]

VALUE_TYPES = ["High Value", "Normal Value", "Low Value"]
VALUE_TYPE_PROBS = [0.4, 0.4, 0.2]

NUM_BUSINESS_GROUPS = 5


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Generate the simulated tables.

        Args:
            num_stores: number of stores in the store dimension table.
            num_sales: number of rows in the sales detail table.

        Returns:
            (store_df, sales_df, warehouse_df) as pandas DataFrames.
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    # Store dimension table
    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores):
        today = pd.Timestamp.today().normalize()
        earliest_open = today - pd.Timedelta(days=6 * 365)
        latest_open = today - pd.Timedelta(days=365)
        open_span = (latest_open - earliest_open).days

        records = []
        for i in range(num_stores):
            if i == 0:
                value_type = "High Value"  # guarantee at least one high-value store
            else:
                value_type = self.rng.choice(VALUE_TYPES, p=VALUE_TYPE_PROBS)

            region = ORG_REGIONS[int(self.rng.integers(len(ORG_REGIONS)))]
            city = ORG_CITIES[region][int(self.rng.integers(len(ORG_CITIES[region])))]
            org_path = f"HQ/{region}/{city}/Store-{i + 1:04d}"

            brand = BRAND_NAMES[int(self.rng.integers(len(BRAND_NAMES)))]
            if self.rng.random() < 0.08:
                brand = None  # simulated missing brand name

            opening = earliest_open + pd.Timedelta(days=int(self.rng.integers(open_span + 1)))

            records.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": PRIVATE_DOMAIN_TYPES[
                        int(self.rng.integers(len(PRIVATE_DOMAIN_TYPES)))
                    ],
                    "a_value_type": str(value_type),
                    "opening_date": opening,
                }
            )

        store_df = pd.DataFrame(records)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    # ------------------------------------------------------------------ #
    # Warehouse information table
    # ------------------------------------------------------------------ #
    def _generate_warehouses(self):
        records = []
        for k in range(NUM_BUSINESS_GROUPS):
            records.append(
                {
                    "biz_id": f"BIZ{k + 1:03d}",
                    "git_repo": f"wh-repo-{k + 1:03d}",
                }
            )
        return pd.DataFrame(records)

    # ------------------------------------------------------------------ #
    # Sales detail table
    # ------------------------------------------------------------------ #
    def _generate_sales(self, store_df, warehouse_df, num_sales):
        today = pd.Timestamp.today().normalize()
        biz_ids = warehouse_df["biz_id"].tolist()
        num_stores = len(store_df)

        records = []
        for j in range(num_sales):
            if j < num_stores:
                store_idx = j  # every store receives at least one transaction
            else:
                store_idx = int(self.rng.integers(num_stores))
            store_row = store_df.iloc[store_idx]
            opening = pd.Timestamp(store_row["opening_date"])

            span = max((today - opening).days, 1)
            trans_date = opening + pd.Timedelta(days=int(self.rng.integers(span)))
            amount = round(float(self.rng.lognormal(mean=6.5, sigma=0.8)), 2)

            # The first transaction of each store is always clean.
            if j >= num_stores:
                roll = self.rng.random()
                if roll < 0.02:
                    # transaction dated before the store opened (outlier)
                    trans_date = opening - pd.Timedelta(days=int(self.rng.integers(1, 31)))

                roll_amount = self.rng.random()
                if roll_amount < 0.03:
                    amount = np.nan  # NULL amount
                elif roll_amount < 0.05:
                    amount = -abs(amount) if self.rng.random() < 0.5 else 0.0  # non-positive

            records.append(
                {
                    "trans_date": trans_date,
                    "store_key": store_row["store_key"],
                    "amount": amount,
                    "biz_id": biz_ids[int(self.rng.integers(len(biz_ids)))],
                }
            )

        sales_df = pd.DataFrame(
            records, columns=["trans_date", "store_key", "amount", "biz_id"]
        )
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = sales_df["amount"].astype(float)

        # Inject duplicated transactions (copies of existing non-protected rows).
        # Rows 0..num_stores-1 are the protected clean first transactions.
        candidates = list(range(num_stores, len(sales_df)))
        if len(candidates) > 2:
            num_dups = max(1, int(len(candidates) * 0.03))
            for _ in range(num_dups):
                target = candidates[int(self.rng.integers(len(candidates)))]
                source = int(self.rng.integers(len(sales_df)))
                if target != source:
                    sales_df.loc[target, ["trans_date", "store_key", "amount", "biz_id"]] = (
                        sales_df.loc[source, ["trans_date", "store_key", "amount", "biz_id"]].values
                    )

        sales_df = sales_df.reset_index(drop=True)
        return sales_df
