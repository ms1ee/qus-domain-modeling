"""Simulated multi-source data generator for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    HIGH_VALUE_LABEL = "High Value"
    NON_HIGH_VALUE_LABELS = ["Normal Value", "Low Value"]
    BRANDS = [
        "Luxora",
        "Aurelia Boutique",
        "Maison Verde",
        "Nova Jewel",
        "Silk and Stone",
        "Prime Atelier",
    ]
    PRIVATE_DOMAIN_TYPES = [
        "Mini Program",
        "Official Account",
        "Enterprise WeChat",
        "App",
        "Community Group",
    ]
    REGIONS = ["East China", "North China", "South China", "West China"]
    WAREHOUSE_COUNT = 5
    HISTORY_DAYS = 730

    STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "opening_date",
        "a_value_type",
    ]
    SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)
        self.today = pd.Timestamp(datetime.now().date())

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = max(0, int(num_stores))
        num_sales = max(0, int(num_sales))
        store_df = self._generate_stores(num_stores)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales, warehouse_df)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        rows = []
        for i in range(num_stores):
            key = i + 1
            if i % 3 != 2:
                a_type = self.HIGH_VALUE_LABEL
            else:
                a_type = str(self.rng.choice(self.NON_HIGH_VALUE_LABELS))
            ptype = self.PRIVATE_DOMAIN_TYPES[i % len(self.PRIVATE_DOMAIN_TYPES)]
            brand = str(self.rng.choice(self.BRANDS))
            # Simulate missing brand names (later filled with a default value)
            if i > 0 and self.rng.random() < 0.1:
                brand = None
            region = self.REGIONS[i % len(self.REGIONS)]
            opening = pd.Timestamp("2019-01-01") + pd.Timedelta(
                days=int(self.rng.integers(0, 1460))
            )
            rows.append(
                {
                    "store_key": key,
                    "store_id": f"ST{key:05d}",
                    "brand_name": brand,
                    "org_path": f"{region}/City-{(i % 7) + 1:02d}/Store-{key:03d}",
                    "private_domain_type": ptype,
                    "opening_date": opening,
                    "a_value_type": a_type,
                }
            )
        return pd.DataFrame(rows, columns=self.STORE_COLUMNS)

    def _generate_warehouses(self):
        rows = [
            {
                "biz_id": f"BIZ{i + 1:03d}",
                "git_repo": f"warehouse-repo-{i + 1:02d}",
            }
            for i in range(self.WAREHOUSE_COUNT)
        ]
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)

    def _generate_sales(self, store_df, num_sales, warehouse_df):
        if store_df.empty or num_sales <= 0 or warehouse_df.empty:
            return pd.DataFrame(columns=self.SALES_COLUMNS)

        n = len(store_df)
        base_count = min(n, num_sales)
        # Make sure every store gets at least one transaction when possible
        idx = np.concatenate(
            [np.arange(base_count), self.rng.integers(0, n, size=num_sales - base_count)]
        ).astype(int)

        keys = store_df["store_key"].to_numpy()
        open_s = pd.to_datetime(store_df["opening_date"]).reset_index(drop=True)
        cutoff = self.today - pd.Timedelta(days=self.HISTORY_DAYS)
        start_s = open_s.where(open_s >= cutoff, cutoff)
        end_day = self.today - pd.Timedelta(days=1)
        spans = np.maximum((end_day - start_s).dt.days.to_numpy(), 0)

        row_start = start_s.iloc[idx].reset_index(drop=True)
        row_span = spans[idx]
        offsets = np.floor(self.rng.random(num_sales) * (row_span + 1)).astype(np.int64)
        trans_date = row_start + pd.Series(pd.to_timedelta(offsets, unit="D"))

        amount = np.round(self.rng.uniform(50.0, 5000.0, size=num_sales), 2).astype(float)
        biz_ids = self.rng.choice(warehouse_df["biz_id"].to_numpy(), size=num_sales)

        # Inject data-quality issues only into rows after the clean base block
        extra = np.arange(num_sales) >= base_count
        draw = self.rng.random(num_sales)
        null_mask = extra & (draw < 0.03)
        nonpos_mask = extra & (draw >= 0.03) & (draw < 0.06)
        pre_mask = extra & (draw >= 0.06) & (draw < 0.08)

        amount[null_mask] = np.nan
        k = int(nonpos_mask.sum())
        if k > 0:
            amount[nonpos_mask] = -np.round(self.rng.uniform(0.0, 100.0, size=k), 2)

        row_open = open_s.iloc[idx].reset_index(drop=True)
        pre_dates = row_open - pd.Timedelta(days=10)
        trans_date = trans_date.where(~pre_mask, pre_dates)

        sales_df = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(trans_date).to_numpy(),
                "store_key": keys[idx].astype(int),
                "amount": amount,
                "biz_id": biz_ids,
            },
            columns=self.SALES_COLUMNS,
        )

        # Inject duplicate rows (same biz_id + trans_date + store_id)
        if base_count > 0:
            dup_count = max(1, num_sales // 30)
            src = self.rng.integers(0, base_count, size=dup_count)
            sales_df = pd.concat([sales_df, sales_df.iloc[src]], ignore_index=True)

        perm = self.rng.permutation(len(sales_df))
        sales_df = sales_df.iloc[perm].reset_index(drop=True)
        return sales_df
