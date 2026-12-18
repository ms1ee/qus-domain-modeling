from datetime import datetime

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    BRANDS = ["Luxe Avenue", "Aurora Boutique", "Velvet Crown", "Noble Thread", None]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/West/Chengdu",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
    ]
    DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    DOMAIN_WEIGHTS = [0.4, 0.35, 0.25]
    VALUE_TYPES = ["High", "Medium", "Low"]
    VALUE_WEIGHTS = [0.5, 0.3, 0.2]
    WAREHOUSES = {
        "BIZ001": "WH-EAST-01",
        "BIZ002": "WH-WEST-02",
        "BIZ003": "WH-NORTH-03",
        "BIZ004": "WH-SOUTH-04",
        "BIZ005": "WH-CENTRAL-05",
    }

    STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
    ]
    SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self, seed: int = 42):
        self._rng = np.random.default_rng(seed)
        self._today = pd.Timestamp(datetime.now().date())

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        store_df = self._generate_stores(num_stores)
        sales_df = self._generate_sales(store_df, num_sales)
        warehouse_df = self._generate_warehouses()
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores):
        rows = []
        for i in range(max(0, num_stores)):
            if i == 0:
                # Guarantee at least one qualifying high-value store.
                value_type = "High"
                domain = "Headquarters Direct"
            else:
                value_type = str(self._rng.choice(self.VALUE_TYPES, p=self.VALUE_WEIGHTS))
                domain = str(self._rng.choice(self.DOMAIN_TYPES, p=self.DOMAIN_WEIGHTS))
            brand = self.BRANDS[int(self._rng.integers(len(self.BRANDS)))]
            org_path = self.ORG_PATHS[int(self._rng.integers(len(self.ORG_PATHS)))]
            days_open = int(self._rng.integers(400, 1500))
            opening_date = self._today - pd.Timedelta(days=days_open)
            rows.append(
                {
                    "store_key": i + 1,
                    "store_id": f"S{i + 1:04d}",
                    "brand_name": brand,
                    "org_path": org_path,
                    "private_domain_type": domain,
                    "a_value_type": value_type,
                    "opening_date": opening_date,
                }
            )
        return pd.DataFrame(rows, columns=self.STORE_COLUMNS)

    def _generate_sales(self, store_df, num_sales):
        if store_df.empty or num_sales <= 0:
            return pd.DataFrame(columns=self.SALES_COLUMNS)

        biz_ids = list(self.WAREHOUSES.keys())
        num_stores = len(store_df)
        rows = []
        for k in range(num_sales):
            # First sale of every store is clean so every store has valid data.
            clean = k < num_stores
            idx = k if clean else int(self._rng.integers(num_stores))
            store = store_df.iloc[idx]
            opening = pd.Timestamp(store["opening_date"])
            span = max(1, (self._today - opening).days)
            if clean:
                offset = int(self._rng.integers(1, span + 1))
            else:
                offset = int(self._rng.integers(0, span + 1))
            trans_date = opening + pd.Timedelta(days=offset)
            amount = round(float(self._rng.uniform(100, 20000)), 2)
            biz_id = biz_ids[int(self._rng.integers(len(biz_ids)))]

            if not clean:
                r = float(self._rng.random())
                if r < 0.05:
                    amount = None  # NULL amount
                elif r < 0.08:
                    amount = -abs(amount)  # non-positive amount
                elif r < 0.11:
                    trans_date = opening - pd.Timedelta(days=int(self._rng.integers(1, 30)))

            row = {
                "trans_date": trans_date,
                "store_key": int(store["store_key"]),
                "amount": amount,
                "biz_id": biz_id,
            }
            rows.append(row)
            if not clean and float(self._rng.random()) < 0.03:
                rows.append(dict(row))  # duplicate record for deduplication
        return pd.DataFrame(rows, columns=self.SALES_COLUMNS)

    def _generate_warehouses(self):
        rows = [{"biz_id": b, "git_repo": repo} for b, repo in self.WAREHOUSES.items()]
        return pd.DataFrame(rows, columns=self.WAREHOUSE_COLUMNS)
