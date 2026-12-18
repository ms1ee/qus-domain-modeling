"""Simulated data generation for high-value retail store operations analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = ["Luxe Atelier", "Aurora Jewelry", "Maison Noir", "Crest Watches", "Velvet Couture"]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise"]
    PRIVATE_DOMAIN_PROBS = [0.4, 0.4, 0.2]
    BIZ_IDS = ["BG01", "BG02", "BG03"]
    WAREHOUSE_REPOS = {"BG01": "wh-east-01", "BG02": "wh-west-02", "BG03": "wh-south-03"}
    SALES_LOOKBACK_DAYS = 365

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores is None or int(num_stores) <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales is None or int(num_sales) < 0:
            raise ValueError("num_sales must be a non-negative integer")
        num_stores = int(num_stores)
        num_sales = int(num_sales)

        store_df, biz_list = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, biz_list, num_sales)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, num_stores):
        today = pd.Timestamp.now().normalize()
        rows = []
        biz_list = []
        for i in range(num_stores):
            store_key = 1001 + i
            store_id = f"S{i + 1:04d}"
            brand = None if self.rng.random() < 0.15 else str(self.rng.choice(self.BRANDS))
            org_path = (
                f"Group/Region{int(self.rng.integers(1, 5))}/"
                f"City{int(self.rng.integers(1, 10))}/{store_id}"
            )
            if i == 0:
                private_type = "Headquarters Direct"
                a_value_type = "High Value"
            else:
                private_type = str(self.rng.choice(self.PRIVATE_DOMAIN_TYPES, p=self.PRIVATE_DOMAIN_PROBS))
                a_value_type = "High Value" if self.rng.random() < 0.8 else "Standard"
            opening_date = today - pd.Timedelta(days=int(self.rng.integers(400, 1200)))
            rows.append({
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_type,
                "a_value_type": a_value_type,
                "opening_date": opening_date,
            })
            biz_list.append(self.BIZ_IDS[i % len(self.BIZ_IDS)])

        store_df = pd.DataFrame(rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df, biz_list

    # ------------------------------------------------------------------- sales
    def _generate_sales(self, store_df, biz_list, num_sales):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        today = pd.Timestamp.now().normalize()
        num_stores = len(store_df)
        keys = store_df["store_key"].tolist()
        openings = [pd.Timestamp(x) for x in store_df["opening_date"]]
        lookback_start = today - pd.Timedelta(days=self.SALES_LOOKBACK_DAYS)

        store_idx = np.arange(num_sales) % num_stores
        self.rng.shuffle(store_idx)

        rows = []
        for idx in store_idx:
            idx = int(idx)
            start = max(openings[idx], lookback_start)
            span = max((today - start).days, 0)
            offset = int(self.rng.integers(0, span + 1))
            rows.append({
                "trans_date": start + pd.Timedelta(days=offset),
                "store_key": keys[idx],
                "amount": round(float(self.rng.uniform(50, 2000)), 2),
                "biz_id": biz_list[idx],
            })

        # Inject a few dirty records so that the cleansing steps have work to do.
        base_count = len(rows)
        n_dirty = max(1, num_sales // 20)
        for k in range(n_dirty):
            idx = int(store_idx[k % len(store_idx)])
            kind = k % 4
            if kind == 0:  # NULL amount
                rows.append({
                    "trans_date": openings[idx] + pd.Timedelta(days=60),
                    "store_key": keys[idx], "amount": np.nan, "biz_id": biz_list[idx],
                })
            elif kind == 1:  # non-positive amount
                rows.append({
                    "trans_date": lookback_start + pd.Timedelta(days=30),
                    "store_key": keys[idx],
                    "amount": -round(float(self.rng.uniform(1, 500)), 2),
                    "biz_id": biz_list[idx],
                })
            elif kind == 2:  # transaction before store opening date
                rows.append({
                    "trans_date": openings[idx] - pd.Timedelta(days=int(self.rng.integers(1, 30))),
                    "store_key": keys[idx],
                    "amount": round(float(self.rng.uniform(50, 500)), 2),
                    "biz_id": biz_list[idx],
                })
            else:  # duplicate of an existing record (same biz_id + trans_date + store)
                if base_count > 0:
                    j = int(self.rng.integers(0, base_count))
                    dup = dict(rows[j])
                    dup["amount"] = round(float(dup["amount"]) + 10.0, 2)
                    rows.append(dup)

        sales_df = pd.DataFrame(rows, columns=columns)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        sales_df["store_key"] = sales_df["store_key"].astype(int)
        return sales_df.reset_index(drop=True)

    # --------------------------------------------------------------- warehouse
    def _generate_warehouses(self):
        return pd.DataFrame({
            "biz_id": list(self.WAREHOUSE_REPOS.keys()),
            "git_repo": list(self.WAREHOUSE_REPOS.values()),
        })
