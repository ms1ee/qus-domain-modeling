"""Simulated multi-source data generation for high-value store analytics."""

import numpy as np
import pandas as pd

try:
    from .data_processor import HIGH_VALUE_TYPE, RELEVANT_PRIVATE_DOMAIN_TYPES
except ImportError:  # executed as a script from within src/
    from data_processor import HIGH_VALUE_TYPE, RELEVANT_PRIVATE_DOMAIN_TYPES


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = [
        "Luxe Atelier", "Aurora Jewelry", "Maison Verde",
        "Crown Timepiece", "Velvet Cosmetics", "Noble Leather",
    ]
    REGIONS = ["North", "South", "East", "West"]
    OTHER_DOMAIN_TYPES = ["Ordinary Store", "Franchise Store", "Outlet Store"]
    NORMAL_VALUE_TYPE = "Normal Value"
    WAREHOUSE_COUNT = 5
    HISTORY_DAYS = 730
    OPENING_START = pd.Timestamp("2019-01-01")
    OPENING_RANGE_DAYS = 1461

    STORE_COLUMNS = [
        "store_key", "store_id", "brand_name", "org_path",
        "private_domain_type", "a_value_type", "opening_date",
    ]
    SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, int(num_sales))
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ #
    def _generate_stores(self, n):
        rows = []
        for i in range(n):
            store_key = i + 1
            store_id = f"ST{1000 + i}"

            brand = self.BRANDS[int(self.rng.integers(len(self.BRANDS)))]
            if i > 0 and self.rng.random() < 0.08:
                brand = None  # missing brand, to be filled during cleansing

            region = self.REGIONS[int(self.rng.integers(len(self.REGIONS)))]
            org_path = f"{region}/City-{i % 5 + 1}/{store_id}"

            if i < 2 or self.rng.random() < 0.7:
                domain = RELEVANT_PRIVATE_DOMAIN_TYPES[
                    int(self.rng.integers(len(RELEVANT_PRIVATE_DOMAIN_TYPES)))
                ]
            else:
                domain = self.OTHER_DOMAIN_TYPES[int(self.rng.integers(len(self.OTHER_DOMAIN_TYPES)))]

            high = i < 2 or self.rng.random() < 0.4
            a_value_type = HIGH_VALUE_TYPE if high else self.NORMAL_VALUE_TYPE

            offset = int(self.rng.integers(self.OPENING_RANGE_DAYS))
            opening = self.OPENING_START + pd.Timedelta(days=offset)

            rows.append({
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": domain,
                "a_value_type": a_value_type,
                "opening_date": opening,
            })
        return pd.DataFrame(rows, columns=self.STORE_COLUMNS)

    def _generate_warehouses(self):
        rows = [
            {"biz_id": f"BIZ{i + 1:03d}", "git_repo": f"wh-repo-{i + 1:02d}"}
            for i in range(self.WAREHOUSE_COUNT)
        ]
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, warehouse_df, n):
        if n == 0:
            return pd.DataFrame(columns=self.SALES_COLUMNS)

        today = pd.Timestamp.now().normalize()
        window_start = today - pd.Timedelta(days=self.HISTORY_DAYS)

        eligible_mask = (
            (store_df["a_value_type"] == HIGH_VALUE_TYPE)
            & store_df["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES)
        )
        eligible_idx = list(store_df.index[eligible_mask])
        biz_ids = warehouse_df["biz_id"].tolist()

        records = []
        for _ in range(n):
            if eligible_idx and self.rng.random() < 0.7:
                idx = eligible_idx[int(self.rng.integers(len(eligible_idx)))]
            else:
                idx = int(self.rng.integers(len(store_df)))
            store = store_df.loc[idx]

            opening = pd.Timestamp(store["opening_date"])
            start = max(opening, window_start)
            span = (today - start).days
            if span < 0:
                start = today
                span = 0
            trans = start + pd.Timedelta(days=int(self.rng.integers(span + 1)))

            amount = round(float(self.rng.uniform(200.0, 3000.0)), 2)
            biz = biz_ids[int(self.rng.integers(len(biz_ids)))]

            roll = self.rng.random()
            if roll < 0.02:
                amount = np.nan  # NULL amount
            elif roll < 0.04:
                amount = -amount  # abnormal non-positive amount
            elif roll < 0.06:
                trans = opening - pd.Timedelta(days=30)  # before store opening

            records.append({
                "trans_date": trans,
                "store_key": int(store["store_key"]),
                "amount": amount,
                "biz_id": biz,
            })

        sales_df = pd.DataFrame(records, columns=self.SALES_COLUMNS)

        # Inject duplicate records (same biz_id + trans_date + store) for deduplication.
        dup_count = max(1, int(n * 0.03))
        dup_idx = self.rng.integers(len(sales_df), size=dup_count)
        sales_df = pd.concat([sales_df, sales_df.iloc[dup_idx]], ignore_index=True)
        return sales_df
