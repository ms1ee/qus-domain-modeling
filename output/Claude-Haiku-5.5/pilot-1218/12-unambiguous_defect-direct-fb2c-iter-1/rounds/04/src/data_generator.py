"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Mini Program", "Official Account"]
    RELEVANT_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
    NON_HIGH_VALUE_TYPES = ["Normal Value", "Low Value"]
    BRAND_NAMES = [
        "Luxe Atelier",
        "Aurora Jewelry",
        "Velvet Watch Co",
        "Noble Leather",
        "Crystal Cosmetics",
        "Summit Outdoor",
        "Pearl Boutique",
        "Iron Crest Tools",
    ]
    REGIONS = {
        "East China": ["Shanghai", "Hangzhou", "Nanjing"],
        "South China": ["Shenzhen", "Guangzhou"],
        "North China": ["Beijing", "Tianjin"],
    }
    NUM_BUSINESS_GROUPS = 5

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1 or num_sales < 1:
            raise ValueError("num_stores and num_sales must be positive integers")

        today = pd.Timestamp(datetime.now().date())
        store_df = self._generate_stores(num_stores, today)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------ stores
    def _generate_stores(self, num_stores, today):
        rows = []
        region_names = list(self.REGIONS.keys())
        for i in range(num_stores):
            region = region_names[int(self._rng.integers(len(region_names)))]
            cities = self.REGIONS[region]
            city = cities[int(self._rng.integers(len(cities)))]
            district = int(self._rng.integers(1, 6))
            org_path = f"{region}/{city}/District-{district}"

            brand = self.BRAND_NAMES[i % len(self.BRAND_NAMES)]
            if i % 7 == 6:
                brand = None  # simulate missing brand names

            private_domain_type = self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)]
            if i % 3 != 2:
                a_value_type = "High Value"
            else:
                a_value_type = self.NON_HIGH_VALUE_TYPES[int(self._rng.integers(len(self.NON_HIGH_VALUE_TYPES)))]

            opening_date = today - pd.Timedelta(days=int(self._rng.integers(180, 901)))

            rows.append(
                {
                    "store_key": i + 1,
                    "store_id": f"S{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": private_domain_type,
                    "a_value_type": a_value_type,
                    "opening_date": opening_date,
                }
            )

        store_df = pd.DataFrame(
            rows,
            columns=[
                "store_key",
                "store_id",
                "brand_name",
                "org_path",
                "private_domain_type",
                "a_value_type",
                "opening_date",
            ],
        )
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    # -------------------------------------------------------------- warehouses
    def _generate_warehouses(self):
        rows = []
        for k in range(1, self.NUM_BUSINESS_GROUPS + 1):
            rows.append({"biz_id": f"BG{k:03d}", "git_repo": f"wh-repo-{k:02d}"})
        return pd.DataFrame(rows, columns=["biz_id", "git_repo"])

    # ------------------------------------------------------------------- sales
    def _generate_sales(self, store_df, warehouse_df, num_sales):
        biz_ids = warehouse_df["biz_id"].tolist()
        n_dup = num_sales // 20 if num_sales >= 20 else 0
        n_base = num_sales - n_dup

        relevant_mask = (store_df["a_value_type"] == "High Value") & store_df[
            "private_domain_type"
        ].isin(self.RELEVANT_PRIVATE_DOMAIN_TYPES)
        candidates = np.where(relevant_mask.to_numpy())[0]
        all_idx = np.arange(len(store_df))
        opening_lookup = store_df.set_index("store_key")["opening_date"]

        today = pd.Timestamp(datetime.now().date())
        rows = []
        for _ in range(n_base):
            if len(candidates) > 0 and self._rng.random() < 0.85:
                idx = int(candidates[int(self._rng.integers(len(candidates)))])
            else:
                idx = int(all_idx[int(self._rng.integers(len(all_idx)))])
            srow = store_df.iloc[idx]
            span_days = max((today - srow["opening_date"]).days, 0)
            trans_date = srow["opening_date"] + pd.Timedelta(days=int(self._rng.integers(0, span_days + 1)))
            amount = round(float(self._rng.uniform(20, 3000)), 2)
            biz_id = biz_ids[int(self._rng.integers(len(biz_ids)))]
            rows.append(
                {
                    "trans_date": trans_date,
                    "store_key": int(srow["store_key"]),
                    "store_id": srow["store_id"],
                    "amount": amount,
                    "biz_id": biz_id,
                }
            )

        sales_df = pd.DataFrame(
            rows, columns=["trans_date", "store_key", "store_id", "amount", "biz_id"]
        )

        # Inject dirty records: NULL amounts, non-positive amounts, pre-opening dates.
        if n_base >= 10:
            perm = self._rng.permutation(n_base)
            k = max(1, n_base // 20)
            null_idx = perm[:k]
            neg_idx = perm[k:2 * k]
            early_idx = perm[2 * k:3 * k]
            sales_df.loc[null_idx, "amount"] = np.nan
            if len(neg_idx) > 0:
                sales_df.loc[neg_idx, "amount"] = -sales_df.loc[neg_idx, "amount"]
            for i in early_idx:
                opening = opening_lookup.loc[sales_df.loc[i, "store_key"]]
                sales_df.loc[i, "trans_date"] = opening - pd.Timedelta(days=int(self._rng.integers(1, 30)))

        # Inject duplicate records (same biz_id + trans_date + store_id).
        if n_dup > 0:
            src = self._rng.integers(0, n_base, size=n_dup)
            dups = sales_df.iloc[src].copy()
            sales_df = pd.concat([sales_df, dups], ignore_index=True)

        sales_df = sales_df.iloc[self._rng.permutation(len(sales_df))].reset_index(drop=True)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = sales_df["amount"].astype(float)
        return sales_df
