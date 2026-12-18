"""Simulated multi-source data generator for high-value store analytics."""

from datetime import date, timedelta

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    BRANDS = ["Luxora", "Aurelle", "Maison Vert", "Noble Pine", "Crest and Co"]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004"]
    WAREHOUSE_REPOS = ["git-wh-east-01", "git-wh-west-02", "git-wh-south-03", "git-wh-north-04"]
    HISTORY_DAYS = 1095  # transactions are spread over roughly the last 3 years
    MIN_AMOUNT = 500.0
    MAX_AMOUNT = 20000.0

    STORE_COLUMNS = [
        "store_key", "store_id", "brand_name", "org_path",
        "private_domain_type", "a_value_type", "opening_date",
    ]
    SALES_COLUMNS = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed=None):
        self._rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """
        Generate the simulated tables.

        num_stores: number of stores in the store dimension table.
        num_sales: number of sales transactions generated per store (before
                   injected dirty records and duplicates).

        Returns (store_df, sales_df, warehouse_df) as pandas DataFrames.
        """
        if num_stores < 0 or num_sales < 0:
            raise ValueError("num_stores and num_sales must be non-negative")

        today = date.today()
        store_rows = self._generate_stores(int(num_stores), today)
        store_df = pd.DataFrame(store_rows, columns=self.STORE_COLUMNS)

        sales_rows = self._generate_sales(store_df, int(num_sales), today)
        sales_df = pd.DataFrame(sales_rows, columns=self.SALES_COLUMNS)

        warehouse_df = pd.DataFrame(
            {"biz_id": self.BIZ_IDS, "git_repo": self.WAREHOUSE_REPOS},
            columns=self.WAREHOUSE_COLUMNS,
        )
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Store dimension
    # ------------------------------------------------------------------
    def _generate_stores(self, num_stores, today):
        rng = self._rng
        rows = []
        for i in range(num_stores):
            if i == 0:
                a_value, pdt = "High", "Headquarters Direct"
            elif i == 1:
                a_value, pdt = "High", "Regional Focus"
            else:
                a_value = "High" if rng.random() < 0.6 else "Low"
                pdt = self.PRIVATE_DOMAIN_TYPES[int(rng.integers(len(self.PRIVATE_DOMAIN_TYPES)))]

            # Some brand names are left empty to exercise the missing-value handling.
            brand = None if rng.random() < 0.1 else self.BRANDS[int(rng.integers(len(self.BRANDS)))]
            opening = today - timedelta(days=int(rng.integers(1200, 3000)))
            org_path = (
                f"Group/Region{int(rng.integers(1, 4))}/City{int(rng.integers(1, 8))}"
                f"/Store{i + 1:04d}"
            )
            rows.append({
                "store_key": f"SK{i + 1:05d}",
                "store_id": f"S{i + 1:04d}",
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": pdt,
                "a_value_type": a_value,
                "opening_date": opening,
            })
        return rows

    # ------------------------------------------------------------------
    # Sales detail
    # ------------------------------------------------------------------
    def _generate_sales(self, store_df, num_sales, today):
        rng = self._rng
        opening_map = dict(zip(store_df["store_key"], store_df["opening_date"]))
        rows = []

        for idx, store in enumerate(store_df.itertuples(index=False)):
            biz = self.BIZ_IDS[idx % len(self.BIZ_IDS)]
            for _ in range(num_sales):
                trans = today - timedelta(days=int(rng.integers(0, self.HISTORY_DAYS)))
                amount = round(float(rng.uniform(self.MIN_AMOUNT, self.MAX_AMOUNT)), 2)
                rows.append([trans, store.store_key, store.store_id, amount, biz])

        # Inject dirty records: NULL amounts, non-positive amounts, dates before opening.
        for row in rows:
            r = rng.random()
            if r < 0.03:
                row[3] = np.nan
            elif r < 0.05:
                row[3] = -round(float(rng.uniform(0.0, 100.0)), 2)
            elif r < 0.07:
                opening = opening_map.get(row[1], today)
                row[0] = opening - timedelta(days=int(rng.integers(1, 60)))

        # Inject duplicates on the composite key (biz_id, trans_date, store_id).
        n_dup = int(0.02 * len(rows))
        for _ in range(n_dup):
            if rows:
                src = rows[int(rng.integers(len(rows)))]
                rows.append(list(src))
        return rows
