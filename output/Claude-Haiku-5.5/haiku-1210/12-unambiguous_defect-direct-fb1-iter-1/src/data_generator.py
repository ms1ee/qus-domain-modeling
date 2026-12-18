"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRAND_NAMES = [
        "Luxe Atelier",
        "Aurora Jewelry",
        "Velvet Watch",
        "Noble Leather",
        "Crystal Cosmetics",
    ]
    REGIONS = {
        "East China": ["Shanghai", "Hangzhou", "Nanjing"],
        "North China": ["Beijing", "Tianjin"],
        "South China": ["Shenzhen", "Guangzhou"],
    }
    PRIVATE_DOMAIN_TYPES = [
        "Enterprise WeChat",
        "Mini Program",
        "App",
        "Official Account",
        "Offline Community",
    ]
    RELEVANT_PRIVATE_DOMAIN_TYPES = ["Enterprise WeChat", "Mini Program", "App"]
    OTHER_VALUE_TYPES = ["Medium Value", "Low Value"]
    BIZ_IDS = ["BG001", "BG002", "BG003", "BG004", "BG005", "BG006"]
    WAREHOUSE_REPOS = ["wh-east-01", "wh-north-02", "wh-south-03"]

    STORE_OPEN_START = pd.Timestamp("2019-01-01")
    STORE_OPEN_DAYS = 730
    SALES_START = pd.Timestamp("2022-01-01")
    SALES_DAYS = 1095

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames.

        sales_df has exactly num_sales rows; dirty records and duplicates are
        injected by modifying rows, not by adding rows.
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        # Re-seed so that every call is reproducible.
        self.rng = np.random.default_rng(self.seed)

        store_df = self._generate_store_table(num_stores)
        sales_df = self._generate_sales_table(store_df, num_sales)
        warehouse_df = self._generate_warehouse_table()
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Store dimension table
    # ------------------------------------------------------------------
    def _generate_store_table(self, n):
        rng = self.rng
        regions = list(self.REGIONS.keys())
        rows = []
        for i in range(n):
            key = i + 1
            region = regions[int(rng.integers(len(regions)))]
            cities = self.REGIONS[region]
            city = cities[int(rng.integers(len(cities)))]
            group = int(rng.integers(1, 6))

            if rng.random() < 0.10:
                brand = None  # missing brand, later filled with default
            else:
                brand = self.BRAND_NAMES[int(rng.integers(len(self.BRAND_NAMES)))]

            private = self.PRIVATE_DOMAIN_TYPES[
                int(rng.integers(len(self.PRIVATE_DOMAIN_TYPES)))
            ]

            if rng.random() < 0.70:
                value_type = "High Value"
            else:
                value_type = self.OTHER_VALUE_TYPES[
                    int(rng.integers(len(self.OTHER_VALUE_TYPES)))
                ]

            opening = self.STORE_OPEN_START + pd.Timedelta(
                days=int(rng.integers(0, self.STORE_OPEN_DAYS))
            )

            # Guarantee that the first two stores are relevant high-value stores,
            # so that the processed output is never empty for small simulations.
            if key <= 2:
                value_type = "High Value"
                private = self.RELEVANT_PRIVATE_DOMAIN_TYPES[
                    (key - 1) % len(self.RELEVANT_PRIVATE_DOMAIN_TYPES)
                ]

            rows.append(
                {
                    "store_key": key,
                    "store_id": f"S{key:05d}",
                    "brand_name": brand,
                    "org_path": f"{region}/{city}/Group-{group}",
                    "private_domain_type": private,
                    "a_value_type": value_type,
                    "opening_date": opening,
                }
            )

        df = pd.DataFrame(rows)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    # ------------------------------------------------------------------
    # Sales detail table (with injected dirty records)
    # ------------------------------------------------------------------
    def _generate_sales_table(self, store_df, num_sales):
        columns = ["store_key", "trans_date", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns).astype(
                {"store_key": "int64", "amount": "float64"}
            )

        rng = self.rng
        n = len(store_df)

        # Every store receives at least one transaction when possible.
        if num_sales >= n:
            idx = np.concatenate([np.arange(n), rng.integers(0, n, size=num_sales - n)])
            idx = rng.permutation(idx)
        else:
            idx = rng.choice(n, size=num_sales, replace=False)

        store_keys = np.array(store_df["store_key"].to_numpy()[idx], dtype=np.int64)
        openings = pd.Series(store_df["opening_date"].iloc[idx].to_numpy())

        offsets = rng.integers(0, self.SALES_DAYS, size=num_sales)
        trans = pd.Series(self.SALES_START + pd.to_timedelta(offsets, unit="D"))

        amount = np.round(rng.uniform(100.0, 20000.0, size=num_sales), 2)
        biz = np.array(self.BIZ_IDS, dtype=object)[
            rng.integers(0, len(self.BIZ_IDS), size=num_sales)
        ]

        # Dirty record injection (modifies rows, never adds them)
        nonpos_mask = rng.random(num_sales) < 0.03
        null_mask = rng.random(num_sales) < 0.03
        before_open_mask = rng.random(num_sales) < 0.02

        amount = np.where(nonpos_mask, -amount * 0.5, amount).astype(float)
        amount[null_mask] = np.nan

        pre_days = pd.Series(pd.to_timedelta(rng.integers(1, 60, size=num_sales), unit="D"))
        trans = trans.where(~before_open_mask, openings - pre_days)
        trans_arr = np.array(pd.to_datetime(trans.to_numpy()), dtype="datetime64[ns]")

        # Duplicate injection: overwrite some rows with copies of another row
        # from the same store, so the composite dedup key repeats while the
        # store keeps all of its rows and the total row count is unchanged.
        dup_n = max(1, int(round(num_sales * 0.03)))
        for _ in range(dup_n):
            t = int(rng.integers(num_sales))
            same = np.flatnonzero(store_keys == store_keys[t])
            same = same[same != t]
            if same.size == 0:
                continue
            s = int(rng.choice(same))
            store_keys[t] = store_keys[s]
            trans_arr[t] = trans_arr[s]
            amount[t] = amount[s]
            biz[t] = biz[s]

        df = pd.DataFrame(
            {
                "store_key": store_keys,
                "trans_date": pd.to_datetime(trans_arr),
                "amount": amount,
                "biz_id": biz,
            }
        )
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Warehouse information table
    # ------------------------------------------------------------------
    def _generate_warehouse_table(self):
        repos = [
            self.WAREHOUSE_REPOS[i % len(self.WAREHOUSE_REPOS)]
            for i in range(len(self.BIZ_IDS))
        ]
        return pd.DataFrame({"biz_id": list(self.BIZ_IDS), "git_repo": repos})
