"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
STANDARD_VALUE_TYPE = "Standard Value"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Membership"]
OTHER_PRIVATE_DOMAIN_TYPES = ["Offline Only", "Legacy Pool"]
BRAND_NAMES = ["Luxora", "Aurelia", "Velvet Oak", "Noble Crest", "Maison Lune"]
ORG_PATHS = [
    "HQ/East/Shanghai",
    "HQ/North/Beijing",
    "HQ/South/Shenzhen",
    "HQ/West/Chengdu",
]
BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]
GIT_REPOS = ["wh-east-01", "wh-north-02", "wh-south-03", "wh-west-04", "wh-central-05"]


class DataGenerator:
    """Creates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n):
        now = pd.Timestamp(datetime.now().date())
        all_types = RELEVANT_PRIVATE_DOMAIN_TYPES + OTHER_PRIVATE_DOMAIN_TYPES
        probs = [0.3, 0.25, 0.2, 0.15, 0.1]
        pdt = np.array(self.rng.choice(all_types, size=n, p=probs), dtype=object)
        pdt[0] = RELEVANT_PRIVATE_DOMAIN_TYPES[0]

        is_high = self.rng.random(n) < 0.7
        is_high[0] = True
        avt = np.where(is_high, HIGH_VALUE_TYPE, STANDARD_VALUE_TYPE).astype(object)

        brands = np.array(self.rng.choice(BRAND_NAMES, size=n), dtype=object)
        missing_brand = self.rng.random(n) < 0.1
        brands[missing_brand] = None

        org = np.array(self.rng.choice(ORG_PATHS, size=n), dtype=object)
        days_back = self.rng.integers(365, 1095, size=n)
        opening = [now - pd.Timedelta(days=int(d)) for d in days_back]

        return pd.DataFrame(
            {
                "store_key": np.arange(1, n + 1),
                "store_id": [f"S{k:05d}" for k in range(1, n + 1)],
                "brand_name": brands,
                "org_path": org,
                "private_domain_type": pdt,
                "a_value_type": avt,
                "opening_date": pd.to_datetime(opening),
            }
        )

    def _generate_warehouses(self):
        return pd.DataFrame({"biz_id": BIZ_IDS, "git_repo": GIT_REPOS})

    def _generate_sales(self, store_df, num_sales):
        n_stores = len(store_df)
        store_rows = store_df.reset_index(drop=True)
        now = pd.Timestamp(datetime.now().date())

        store_idx = self.rng.integers(0, n_stores, size=num_sales)
        store_idx[0] = 0  # guarantee at least one clean record for the first store
        biz_idx = self.rng.integers(0, len(BIZ_IDS), size=num_sales)

        records = []
        for i in range(num_sales):
            store = store_rows.iloc[int(store_idx[i])]
            opening = pd.Timestamp(store["opening_date"])
            span_days = max((now - opening).days, 1)
            trans = opening + pd.Timedelta(days=int(self.rng.integers(0, span_days)))
            amount = round(float(self.rng.uniform(50, 3000)), 2)

            if i > 0:
                roll = self.rng.random()
                if roll < 0.02:
                    amount = np.nan  # missing amount
                elif roll < 0.04:
                    if self.rng.random() < 0.5:
                        amount = -round(float(self.rng.uniform(1, 100)), 2)
                    else:
                        amount = 0.0  # non-positive amount outlier
                elif roll < 0.06:
                    trans = opening - pd.Timedelta(days=int(self.rng.integers(1, 60)))

            records.append(
                {
                    "trans_date": trans,
                    "store_key": int(store["store_key"]),
                    "amount": amount,
                    "biz_id": BIZ_IDS[int(biz_idx[i])],
                }
            )

        base = pd.DataFrame(records)
        dup_n = min(max(1, int(round(0.05 * num_sales))), len(base))
        dups = base.sample(n=dup_n, random_state=self.seed).copy()
        dups["amount"] = dups["amount"].apply(
            lambda a: a if pd.isna(a) else round(float(a) * 1.1, 2)
        )

        sales = pd.concat([base, dups], ignore_index=True)
        sales = sales.sample(frac=1, random_state=self.seed).reset_index(drop=True)
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["store_key"] = sales["store_key"].astype(int)
        return sales[["trans_date", "store_key", "amount", "biz_id"]]
