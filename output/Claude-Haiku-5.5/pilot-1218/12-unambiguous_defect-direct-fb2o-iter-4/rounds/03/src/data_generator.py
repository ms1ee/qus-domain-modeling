"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    PRIVATE_DOMAIN_TYPES = [
        "Enterprise WeChat",
        "Membership Community",
        "Mini Program",
        "Official Account",
    ]
    BRAND_NAMES = [
        "Luxe Atelier",
        "Aurum Jewelers",
        "Velvet Watch Co",
        "Noble Leather",
        "Crystal Bloom",
    ]
    ORG_PATHS = [
        "HQ/North/Beijing",
        "HQ/East/Shanghai",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    WAREHOUSES = [
        ("BG01", "wh-north-01"),
        ("BG02", "wh-east-01"),
        ("BG03", "wh-south-01"),
        ("BG04", "wh-west-01"),
    ]

    SALES_START = pd.Timestamp("2021-01-01")
    SALES_SPAN_DAYS = 1461
    OPENING_START = pd.Timestamp("2019-01-01")
    OPENING_SPAN_DAYS = 730

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")
        store_df = self._generate_stores(int(num_stores))
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(int(num_sales), store_df, warehouse_df)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        rows = []
        for i in range(num_stores):
            is_high = (i % 2 == 0)
            brand = self.BRAND_NAMES[i % len(self.BRAND_NAMES)]
            if i % 7 == 3:
                brand = None  # simulate missing brand information
            opening = self.OPENING_START + pd.Timedelta(
                days=int(self.rng.integers(0, self.OPENING_SPAN_DAYS))
            )
            if is_high:
                domain = self.PRIVATE_DOMAIN_TYPES[(i // 2) % len(self.PRIVATE_DOMAIN_TYPES)]
                a_value_type = "High Value"
            else:
                domain = self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)]
                a_value_type = "Normal Value"
            rows.append(
                {
                    "store_key": 1000 + i,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": self.ORG_PATHS[i % len(self.ORG_PATHS)],
                    "private_domain_type": domain,
                    "a_value_type": a_value_type,
                    "opening_date": pd.Timestamp(opening),
                }
            )
        df = pd.DataFrame(rows)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouses(self):
        return pd.DataFrame(self.WAREHOUSES, columns=["biz_id", "git_repo"])

    def _pick_indices(self, n, k):
        k = min(int(k), n)
        if k <= 0:
            return np.array([], dtype=int)
        return self.rng.choice(n, size=k, replace=False)

    def _generate_sales(self, num_sales, store_df, warehouse_df):
        if num_sales == 0:
            return pd.DataFrame(columns=["trans_date", "store_key", "amount", "biz_id"])

        # Round-robin assignment so every store receives transactions.
        store_idx = np.arange(num_sales) % len(store_df)
        stores_for_sales = store_df.iloc[store_idx].reset_index(drop=True)

        offsets = self.rng.integers(0, self.SALES_SPAN_DAYS, size=num_sales)
        trans_date = pd.Series(
            (self.SALES_START + pd.to_timedelta(offsets, unit="D")).values
        ).astype("datetime64[ns]")

        amount = pd.Series(np.round(self.rng.uniform(50, 5000, size=num_sales), 2))
        biz_ids = warehouse_df["biz_id"].to_numpy()
        biz = self.rng.choice(biz_ids, size=num_sales)

        # Inject realistic dirty records for the cleansing stage.
        early_idx = self._pick_indices(num_sales, num_sales // 25)
        if len(early_idx) > 0:
            openings = pd.to_datetime(stores_for_sales["opening_date"]).reset_index(drop=True)
            early_values = (openings.iloc[early_idx] - pd.Timedelta(days=15)).values
            trans_date.iloc[early_idx] = early_values

        null_idx = self._pick_indices(num_sales, num_sales // 25)
        if len(null_idx) > 0:
            amount.iloc[null_idx] = np.nan

        neg_idx = self._pick_indices(num_sales, num_sales // 25)
        if len(neg_idx) > 0:
            amount.iloc[neg_idx] = -np.abs(amount.iloc[neg_idx].fillna(0.0).to_numpy())

        sales = pd.DataFrame(
            {
                "trans_date": trans_date.values,
                "store_key": stores_for_sales["store_key"].to_numpy(),
                "amount": amount.values,
                "biz_id": biz,
            }
        )

        dup_count = num_sales // 50
        if dup_count > 0:
            sales = pd.concat([sales, sales.iloc[:dup_count]], ignore_index=True)

        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"])
        return sales.reset_index(drop=True)
