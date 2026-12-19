"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    SEED = 42
    BRANDS = [
        "Luxora",
        "Maison Aurea",
        "Velvet Crown",
        "Noble Thread",
        "Stellar Vogue",
        "Aurum House",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Headquarters Direct",
        "Regional Focus",
        "Franchise Partner",
        "Online Only",
    ]
    DOMAIN_PROBS = [0.35, 0.35, 0.20, 0.10]
    VALUE_TYPES = ["High Value", "Medium Value", "Low Value"]
    VALUE_PROBS = [0.5, 0.3, 0.2]
    WAREHOUSES = [
        ("BIZ001", "wh-east-01"),
        ("BIZ002", "wh-north-02"),
        ("BIZ003", "wh-south-03"),
    ]

    def __init__(self):
        self._rng = None

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be positive")
        self._rng = np.random.default_rng(self.SEED)
        today = pd.Timestamp.now().normalize()

        store_df = self._generate_stores(num_stores, today)
        warehouse_df = pd.DataFrame(self.WAREHOUSES, columns=["biz_id", "git_repo"])
        sales_df = self._generate_sales(num_sales, store_df, warehouse_df, today)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, n, today):
        rng = self._rng
        store_keys = 1000 + np.arange(n)
        store_ids = [f"S{i + 1:04d}" for i in range(n)]

        brands = []
        org_paths = []
        domains = []
        value_types = []
        for i in range(n):
            if i == 0 or i == 1:
                # Guarantee at least two High Value stores that pass the filters.
                value_types.append("High Value")
                domains.append("Headquarters Direct" if i == 0 else "Regional Focus")
                brands.append(self.BRANDS[i % len(self.BRANDS)])
            else:
                value_types.append(str(rng.choice(self.VALUE_TYPES, p=self.VALUE_PROBS)))
                domains.append(
                    str(rng.choice(self.PRIVATE_DOMAIN_TYPES, p=self.DOMAIN_PROBS))
                )
                if rng.random() < 0.10:
                    brands.append(None)  # simulated missing brand
                else:
                    brands.append(str(rng.choice(self.BRANDS)))
            org_paths.append(str(rng.choice(self.ORG_PATHS)))

        offset_days = rng.integers(200, 1000, size=n).astype("timedelta64[D]")
        opening = today.to_datetime64() - offset_days

        return pd.DataFrame(
            {
                "store_key": store_keys.astype(int),
                "store_id": store_ids,
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": domains,
                "a_value_type": value_types,
                "opening_date": pd.to_datetime(opening),
            }
        )

    def _generate_sales(self, n_sales, store_df, warehouse_df, today):
        rng = self._rng
        columns = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
        if n_sales <= 0:
            return pd.DataFrame(columns=columns)

        n_stores = len(store_df)
        store_idx = np.arange(n_sales) % n_stores  # cyclic assignment: every store gets sales
        opening_np = store_df["opening_date"].to_numpy(dtype="datetime64[ns]")[store_idx]
        span_days = ((today.to_datetime64() - opening_np) / np.timedelta64(1, "D")).astype(int)
        span_days = np.maximum(span_days, 1)
        offsets = np.floor(rng.random(n_sales) * span_days).astype(int)

        forward = opening_np + offsets.astype("timedelta64[D]")
        backward = opening_np - rng.integers(1, 30, size=n_sales).astype("timedelta64[D]")
        pre_opening = rng.random(n_sales) < 0.03  # simulated outliers before opening
        trans_dates = np.where(pre_opening, backward, forward).astype("datetime64[ns]")

        amounts = np.round(rng.uniform(20, 3000, size=n_sales), 2)
        nan_mask = rng.random(n_sales) < 0.02  # simulated NULL amounts
        neg_mask = rng.random(n_sales) < 0.02  # simulated non-positive amounts
        amounts = amounts.astype(float)
        amounts[neg_mask] = 0.0
        amounts[nan_mask] = np.nan

        wh_idx = rng.integers(0, len(warehouse_df), size=n_sales)
        biz_ids = warehouse_df["biz_id"].to_numpy()[wh_idx]

        sales_df = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans_dates),
                "store_key": store_df["store_key"].to_numpy()[store_idx].astype(int),
                "store_id": store_df["store_id"].to_numpy()[store_idx],
                "amount": amounts,
                "biz_id": biz_ids,
            }
        )

        # Simulated duplicate records (same composite key) for deduplication.
        n_dup = max(1, n_sales // 30)
        dups = sales_df.sample(n=min(n_dup, n_sales), random_state=self.SEED)
        sales_df = pd.concat([sales_df, dups], ignore_index=True)
        return sales_df[columns]
