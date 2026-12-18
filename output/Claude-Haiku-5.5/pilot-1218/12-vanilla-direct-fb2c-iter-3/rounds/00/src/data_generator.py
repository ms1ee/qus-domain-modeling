"""Simulated multi-source data generator for high-value store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    BRANDS = [
        "Aurora Luxe", "Velvet Oak", "Crimson Atelier", "Solstice Home",
        "Maison Lune", "Harbor & Pine", "Ivory Thread", "Northwind Goods",
    ]
    REGIONS = ["North Region", "South Region", "East Region", "West Region"]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    A_VALUE_TYPES_OTHER = ["Standard Value", "Low Value"]
    BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005"]
    WAREHOUSE_CODES = ["WH-EAST-01", "WH-WEST-02", "WH-NORTH-03", "WH-SOUTH-04", "WH-CENTRAL-05"]

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be positive")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")
        now = pd.Timestamp(datetime.now()).normalize()
        store_df = self._generate_stores(num_stores, now)
        sales_df = self._generate_sales(store_df, num_sales, now)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, now):
        rng = self.rng
        rows = []
        for i in range(num_stores):
            store_key = i + 1
            if i == 0:
                pdt, avt = "Headquarters Direct", "High Value"
            elif i == 1:
                pdt, avt = "Regional Focus", "High Value"
            else:
                pdt = str(rng.choice(self.PRIVATE_DOMAIN_TYPES))
                if rng.random() < 0.6:
                    avt = "High Value"
                else:
                    avt = str(rng.choice(self.A_VALUE_TYPES_OTHER))
            brand = str(rng.choice(self.BRANDS)) if rng.random() > 0.05 else None
            region = self.REGIONS[i % len(self.REGIONS)]
            opening = now - pd.Timedelta(days=int(rng.integers(730, 1461)))
            rows.append({
                "store_key": store_key,
                "store_id": f"S{store_key:05d}",
                "brand_name": brand,
                "org_path": f"{region}/City{(i % 3) + 1}/Store{store_key:05d}",
                "private_domain_type": pdt,
                "a_value_type": avt,
                "opening_date": opening,
            })
        return pd.DataFrame(rows, columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])

    def _generate_sales(self, store_df, num_sales, now):
        rng = self.rng
        rows = []
        num_stores = len(store_df)
        for j in range(num_sales):
            idx = j if j < num_stores else int(rng.integers(0, num_stores))
            st = store_df.iloc[idx]
            opening = pd.Timestamp(st["opening_date"]).normalize()
            span = max((now - opening).days, 0)
            if rng.random() < 0.02:
                # abnormal record: transaction before store opening
                trans = opening - pd.Timedelta(days=int(rng.integers(1, 60)))
            else:
                trans = opening + pd.Timedelta(days=int(rng.integers(0, span + 1)))
            r = rng.random()
            if r < 0.03:
                amount = None
            elif r < 0.06:
                amount = float(rng.choice([0.0, -round(float(rng.uniform(1, 500)), 2)]))
            else:
                amount = round(float(rng.uniform(200, 10000)), 2)
            biz_id = self.BIZ_IDS[int(st["store_key"] - 1) % len(self.BIZ_IDS)]
            rows.append({
                "trans_date": trans,
                "store_key": int(st["store_key"]),
                "amount": amount,
                "biz_id": biz_id,
            })

        # inject some duplicated records for the deduplication step
        n_dup = int(num_sales * 0.03)
        if rows and n_dup > 0:
            picks = rng.integers(0, len(rows), n_dup)
            rows.extend([dict(rows[int(p)]) for p in picks])

        sales_df = pd.DataFrame(rows, columns=["trans_date", "store_key", "amount", "biz_id"])
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce").astype(float)
        return sales_df

    def _generate_warehouses(self):
        return pd.DataFrame({
            "biz_id": self.BIZ_IDS,
            "git_repo": self.WAREHOUSE_CODES,
        })
