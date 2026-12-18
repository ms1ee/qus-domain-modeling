"""Simulated multi-source data generator for high-value store analytics."""

import random
from datetime import timedelta

import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    BRANDS = [
        "Luxora",
        "Maison Aurel",
        "Velvet Crest",
        "Opal & Co",
        "Serenity Lane",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    DOMAIN_TYPES = [
        "Headquarters Direct",
        "Regional Focus",
        "Franchise Partner",
        "Online Affiliate",
    ]
    NON_HIGH_VALUE_TYPES = ["Standard Value", "Low Value"]
    BIZ_WAREHOUSE = {
        "BG001": "WH-EAST-01",
        "BG002": "WH-NORTH-02",
        "BG003": "WH-SOUTH-03",
        "BG004": "WH-WEST-04",
        "BG005": "WH-CENTRAL-05",
    }

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(int(num_stores), 1)
        num_sales = max(int(num_sales), 0)
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _generate_stores(self, n):
        today = pd.Timestamp.now().normalize()
        rows = []
        for i in range(n):
            if i == 0:
                # Guarantee at least one qualifying store.
                value_type = "High Value"
                domain = "Headquarters Direct"
            else:
                if self.rng.random() < 0.5:
                    value_type = "High Value"
                else:
                    value_type = self.rng.choice(self.NON_HIGH_VALUE_TYPES)
                domain = self.rng.choice(self.DOMAIN_TYPES)
            brand = None if self.rng.random() < 0.08 else self.rng.choice(self.BRANDS)
            opening = today - timedelta(days=self.rng.randint(730, 1095))
            rows.append(
                {
                    "store_key": 100 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self.rng.choice(self.ORG_PATHS),
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )
        columns = [
            "store_key",
            "store_id",
            "brand_name",
            "org_path",
            "private_domain_type",
            "a_value_type",
            "opening_date",
        ]
        df = pd.DataFrame(rows, columns=columns)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_sales(self, store_df, n):
        columns = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
        if n == 0 or store_df.empty:
            return pd.DataFrame(columns=columns)

        today = pd.Timestamp.now().normalize()
        stores = store_df.to_dict("records")
        num_stores = len(stores)
        biz_ids = list(self.BIZ_WAREHOUSE.keys())
        rows = []
        for i in range(n):
            # First pass gives every store at least one transaction.
            idx = i if i < num_stores else self.rng.randrange(num_stores)
            store = stores[idx]
            injected = i >= num_stores
            trans = today - timedelta(days=self.rng.randint(0, 364))
            amount = round(self.rng.uniform(100.0, 3000.0), 2)
            if injected:
                r = self.rng.random()
                if r < 0.05:
                    amount = None  # missing value
                elif r < 0.08:
                    amount = 0.0 if self.rng.random() < 0.5 else -round(self.rng.uniform(1, 200), 2)
                elif r < 0.11:
                    trans = store["opening_date"] - timedelta(days=self.rng.randint(1, 30))
            rows.append(
                {
                    "trans_date": trans,
                    "store_key": store["store_key"],
                    "store_id": store["store_id"],
                    "amount": amount,
                    "biz_id": self.rng.choice(biz_ids),
                }
            )

        # Inject some exact duplicate records.
        dup_count = int(n * 0.03)
        for _ in range(dup_count):
            rows.append(dict(self.rng.choice(rows)))

        self.rng.shuffle(rows)
        df = pd.DataFrame(rows, columns=columns)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df

    def _generate_warehouses(self):
        rows = [{"biz_id": k, "git_repo": v} for k, v in self.BIZ_WAREHOUSE.items()]
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])
