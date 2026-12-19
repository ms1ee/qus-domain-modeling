"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames that mirror the source tables described in the PRD:
the store dimension table, the sales detail table and the warehouse information table.
The generator intentionally injects a few dirty records (NULL amounts, non-positive
amounts, transactions before the opening date, duplicated keys, missing brand names)
so that the cleansing logic of the data processor can be exercised.
"""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

RELEVANT_PRIVATE_DOMAIN_TYPES = ["Enterprise WeChat", "Mini Program", "Membership App"]
OTHER_PRIVATE_DOMAIN_TYPES = ["Offline Only", "Third-Party Platform"]
HIGH_VALUE = "High Value"
NORMAL_VALUE = "Normal Value"

BRAND_NAMES = ["Aurora Luxe", "Maison Vela", "Crest & Co", "Noble Thread", "Lumen Beauty"]
REGIONS = {
    "East": ["Shanghai", "Hangzhou", "Nanjing"],
    "South": ["Shenzhen", "Guangzhou"],
    "North": ["Beijing", "Tianjin"],
    "West": ["Chengdu", "Xian"],
}

HISTORY_WINDOW_DAYS = 730          # transactions fall into the last two years
OPENING_MIN_AGE_DAYS = 770         # opening dates are always before the history window
OPENING_MAX_AGE_DAYS = 1000
FORCED_HIGH_VALUE_STORES = 3       # guarantees that some relevant high-value stores exist


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    def __init__(self):
        self._rng = np.random.default_rng()

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        today = pd.Timestamp(datetime.now().date())
        warehouse_df = self._generate_warehouses(num_stores)
        store_df = self._generate_stores(num_stores, today)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales, today)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ helpers
    def _generate_warehouses(self, num_stores):
        count = max(2, min(5, num_stores))
        rows = []
        for j in range(count):
            rows.append({
                "biz_id": f"BG{j + 1:02d}",
                # warehouse code (PRD: warehouse code git_repo)
                "git_repo": f"WH{j + 1:02d}",
            })
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    def _generate_stores(self, num_stores, today):
        rng = self._rng
        regions = list(REGIONS.keys())
        forced = min(FORCED_HIGH_VALUE_STORES, num_stores)
        rows = []
        for i in range(num_stores):
            region = regions[i % len(regions)]
            cities = REGIONS[region]
            city = cities[int(rng.integers(len(cities)))]
            store_id = f"S{i + 1:04d}"

            if i < forced:
                is_high_value = True
                private_domain = RELEVANT_PRIVATE_DOMAIN_TYPES[i % len(RELEVANT_PRIVATE_DOMAIN_TYPES)]
            else:
                is_high_value = bool(rng.random() < 0.7)
                if rng.random() < 0.75:
                    private_domain = RELEVANT_PRIVATE_DOMAIN_TYPES[
                        int(rng.integers(len(RELEVANT_PRIVATE_DOMAIN_TYPES)))]
                else:
                    private_domain = OTHER_PRIVATE_DOMAIN_TYPES[
                        int(rng.integers(len(OTHER_PRIVATE_DOMAIN_TYPES)))]

            brand = BRAND_NAMES[i % len(BRAND_NAMES)]
            if i >= forced and rng.random() < 0.08:
                brand = None  # missing brand, to be filled with the default value

            age_days = int(rng.integers(OPENING_MIN_AGE_DAYS, OPENING_MAX_AGE_DAYS + 1))
            rows.append({
                "store_key": i + 1,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": f"{region}/{city}/{store_id}",
                "private_domain_type": private_domain,
                "a_value_type": HIGH_VALUE if is_high_value else NORMAL_VALUE,
                "opening_date": today - timedelta(days=age_days),
            })

        store_df = pd.DataFrame(rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        store_df["brand_name"] = store_df["brand_name"].astype(object)
        return store_df

    def _generate_sales(self, store_df, warehouse_df, num_sales, today):
        rng = self._rng
        n_stores = len(store_df)
        store_keys = store_df["store_key"].tolist()
        openings = list(store_df["opening_date"])
        biz_ids = warehouse_df["biz_id"].tolist()

        records = []
        for k in range(num_sales):
            # the first pass guarantees that every store receives at least one sale
            idx = k % n_stores if k < n_stores else int(rng.integers(n_stores))
            opening = pd.Timestamp(openings[idx])
            offset = int(rng.integers(0, HISTORY_WINDOW_DAYS + 1))
            trans_date = today - pd.Timedelta(days=offset)
            amount = round(float(rng.uniform(50, 5000)), 2)

            roll = rng.random()
            if roll < 0.03:
                amount = np.nan                                   # NULL amount
            elif roll < 0.06:
                amount = -round(float(rng.uniform(0, 100)), 2)    # non-positive amount
            elif roll < 0.09:
                trans_date = opening - pd.Timedelta(days=int(rng.integers(1, 30)))

            records.append({
                "trans_date": trans_date,
                "store_key": int(store_keys[idx]),
                "amount": amount,
                "biz_id": biz_ids[int(rng.integers(len(biz_ids)))],
            })

        # inject duplicated composite keys (biz_id + trans_date + store)
        dup_count = max(1, num_sales // 30)
        for _ in range(dup_count):
            source = records[int(rng.integers(len(records)))]
            records.append(dict(source))

        sales_df = pd.DataFrame(records, columns=["trans_date", "store_key", "amount", "biz_id"])
        order = rng.permutation(len(sales_df))
        sales_df = sales_df.iloc[order].reset_index(drop=True)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce").astype(float)
        sales_df["store_key"] = sales_df["store_key"].astype(int)
        return sales_df
