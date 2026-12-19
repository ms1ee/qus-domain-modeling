"""Simulated data generator for high-value retail store operations analytics.

Produces three pandas DataFrames:
  * store_df    : store dimension table
  * sales_df    : sales detail table (linked to stores via store_key)
  * warehouse_df: warehouse information table (linked to sales via biz_id)

The generator intentionally injects a few data-quality issues (missing brand
names, NULL / non-positive amounts, transactions before the opening date and
duplicate records) so that the cleansing logic of the processor is exercised.
"""

import random
from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    BRAND_NAMES = [
        "Aurora Jewelry",
        "Maison Lux",
        "Velvet Atelier",
        "Crown Timepiece",
        "Nova Leather",
        "Silk Harbor",
        "Ember Cosmetics",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
        "HQ/Central/Wuhan",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    VALUE_TYPES = ["High Value", "Medium", "Low"]
    VALUE_TYPE_WEIGHTS = [0.5, 0.3, 0.2]

    def __init__(self, seed=42):
        self._seed = seed
        self._rng = random.Random(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Generate simulated store, sales and warehouse tables.

        Returns:
            (store_df, sales_df, warehouse_df)
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales <= 0:
            raise ValueError("num_sales must be a positive integer")

        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, today)

        num_biz = max(1, (num_stores + 1) // 2)
        biz_ids = [f"BIZ{k + 1:03d}" for k in range(num_biz)]
        warehouse_df = pd.DataFrame(
            {
                "biz_id": biz_ids,
                "git_repo": [f"wh-{k + 1:03d}" for k in range(num_biz)],
            }
        )

        store_biz = [biz_ids[i % num_biz] for i in range(num_stores)]
        sales_df = self._generate_sales(store_df, store_biz, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _generate_stores(self, num_stores, today):
        rows = []
        for i in range(num_stores):
            if i == 0:
                value_type = "High Value"
                domain = "Headquarters Direct"
            elif i == 1:
                value_type = "High Value"
                domain = "Regional Focus"
            else:
                value_type = self._rng.choices(
                    self.VALUE_TYPES, weights=self.VALUE_TYPE_WEIGHTS, k=1
                )[0]
                domain = self._rng.choice(self.PRIVATE_DOMAIN_TYPES)

            brand = None if self._rng.random() < 0.08 else self._rng.choice(self.BRAND_NAMES)
            opening = today - pd.Timedelta(days=self._rng.randint(365 * 2, 365 * 6))
            rows.append(
                {
                    "store_key": 1001 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self._rng.choice(self.ORG_PATHS),
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": pd.Timestamp(opening),
                }
            )
        return pd.DataFrame(rows)

    def _generate_sales(self, store_df, store_biz, num_sales, today):
        store_keys = store_df["store_key"].tolist()
        opening = dict(zip(store_df["store_key"], store_df["opening_date"]))
        biz_of_key = dict(zip(store_keys, store_biz))
        num_stores = len(store_keys)

        rows = []
        for i in range(num_sales):
            # The first pass guarantees every store has at least one clean sale.
            sk = store_keys[i] if i < num_stores else self._rng.choice(store_keys)
            open_date = pd.Timestamp(opening[sk])
            span = max((today - open_date).days, 1)
            trans_date = open_date + pd.Timedelta(days=self._rng.randint(0, span))
            amount = round(self._rng.uniform(50.0, 3000.0), 2)

            if i >= num_stores:
                roll = self._rng.random()
                if roll < 0.02:
                    amount = np.nan
                elif roll < 0.04:
                    amount = -abs(amount)
                elif roll < 0.06:
                    trans_date = open_date - pd.Timedelta(days=self._rng.randint(1, 60))

            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": sk,
                    "amount": amount,
                    "biz_id": biz_of_key[sk],
                }
            )

        # Inject duplicated records (same biz_id + trans_date + store).
        dup_count = max(1, num_sales // 20)
        for _ in range(dup_count):
            rows.append(dict(self._rng.choice(rows)))

        self._rng.shuffle(rows)
        sales_df = pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df.reset_index(drop=True)
