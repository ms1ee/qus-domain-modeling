"""Simulated multi-source data generator for high-value store analytics."""

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    BRAND_NAMES = ["Luxe Atelier", "Maison Verde", "Aurora Goods", "Crest & Co", None]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/North/Beijing",
        "HQ/South/Guangzhou",
        "HQ/West/Chengdu",
    ]
    WAREHOUSES = [
        ("BIZ001", "repo_east"),
        ("BIZ002", "repo_north"),
        ("BIZ003", "repo_south"),
        ("BIZ004", "repo_west"),
    ]

    def __init__(self, seed=42):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be positive")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        warehouse_df = self._generate_warehouse()
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, warehouse_df, num_sales)
        return store_df, sales_df, warehouse_df

    def _generate_warehouse(self):
        return pd.DataFrame(self.WAREHOUSES, columns=["biz_id", "git_repo"])

    def _generate_stores(self, num_stores):
        today = pd.Timestamp.now().normalize()
        rows = []
        for i in range(num_stores):
            # Every even-indexed store is a High value store so that the
            # pipeline always has data to process.
            if i % 2 == 0:
                a_value_type = "High"
            else:
                a_value_type = str(self._rng.choice(["Medium", "Low"]))
            opening = today - pd.Timedelta(days=int(self._rng.integers(365, 365 * 5)))
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": self.BRAND_NAMES[i % len(self.BRAND_NAMES)],
                    "org_path": self.ORG_PATHS[i % len(self.ORG_PATHS)],
                    "private_domain_type": self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)],
                    "a_value_type": a_value_type,
                    "opening_date": opening,
                }
            )
        df = pd.DataFrame(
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
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _make_sale(self, store_row, biz_ids, today, clean):
        opening = pd.Timestamp(store_row["opening_date"])
        span = max((today - opening).days, 1)

        if clean:
            trans_date = opening + pd.Timedelta(days=int(self._rng.integers(0, span)))
            amount = round(float(self._rng.uniform(20, 2000)), 2)
        else:
            # A small share of transactions predates the store opening (outliers).
            if self._rng.random() < 0.03:
                trans_date = opening - pd.Timedelta(days=int(self._rng.integers(1, 60)))
            else:
                trans_date = opening + pd.Timedelta(days=int(self._rng.integers(0, span)))

            amount = round(float(self._rng.uniform(20, 2000)), 2)
            r = self._rng.random()
            if r < 0.03:
                amount = np.nan          # NULL amount
            elif r < 0.05:
                amount = -amount         # negative amount (outlier)
            elif r < 0.07:
                amount = 0.0             # zero amount (outlier)

        biz_id = biz_ids[int(self._rng.integers(0, len(biz_ids)))]
        return {
            "trans_date": trans_date,
            "store_key": store_row["store_key"],
            "amount": amount,
            "biz_id": biz_id,
        }

    def _generate_sales(self, store_df, warehouse_df, num_sales):
        today = pd.Timestamp.now().normalize()
        biz_ids = warehouse_df["biz_id"].tolist()
        n_stores = len(store_df)
        records = []

        for j in range(num_sales):
            if j < n_stores:
                # First pass: guarantee every store has at least one valid sale.
                store_row = store_df.iloc[j]
                records.append(self._make_sale(store_row, biz_ids, today, clean=True))
            else:
                idx = int(self._rng.integers(0, n_stores))
                store_row = store_df.iloc[idx]
                records.append(self._make_sale(store_row, biz_ids, today, clean=False))

        sales_df = pd.DataFrame(
            records, columns=["trans_date", "store_key", "amount", "biz_id"]
        )

        # Inject some exact duplicate records to exercise deduplication.
        if len(sales_df) > 0:
            dup_n = min(len(sales_df), max(1, int(len(sales_df) * 0.05)))
            dups = sales_df.sample(
                n=dup_n,
                replace=False,
                random_state=int(self._rng.integers(0, 2**31 - 1)),
            )
            sales_df = pd.concat([sales_df, dups], ignore_index=True)

        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce")
        return sales_df
