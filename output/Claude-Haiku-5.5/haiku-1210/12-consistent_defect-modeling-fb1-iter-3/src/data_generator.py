"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd


class DataGenerator:
    """Generates simulated store, sales and warehouse tables as pandas DataFrames."""

    BRAND_NAMES = [
        "Luxe Atelier",
        "Aurora Jewels",
        "Velvet Timepiece",
        "Noble Crest",
        "Maison Orelia",
        "Crystal Vogue",
    ]
    ORG_PATHS = [
        "HQ/East/Shanghai",
        "HQ/East/Hangzhou",
        "HQ/North/Beijing",
        "HQ/South/Shenzhen",
        "HQ/West/Chengdu",
    ]
    PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus", "Franchise Partner"]
    PRIVATE_DOMAIN_PROBS = [0.40, 0.35, 0.25]
    VALUE_TYPES = ["High", "Medium", "Low"]
    VALUE_TYPE_PROBS = [0.40, 0.35, 0.25]
    WAREHOUSES = {
        "BIZ001": "retail-repo-east",
        "BIZ002": "retail-repo-north",
        "BIZ003": "retail-repo-south",
        "BIZ004": "retail-repo-west",
        "BIZ005": "retail-repo-central",
    }
    HISTORY_DAYS = 730
    AMOUNT_RANGE = (50.0, 8000.0)
    MISSING_BRAND_RATE = 0.10
    DUPLICATE_RATE = 0.03

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores=10, num_sales=100):
        """Return (store_df, sales_df, warehouse_df)."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        self.rng = np.random.default_rng(self.seed)
        window_end = pd.Timestamp.now().normalize() - pd.Timedelta(days=1)
        window_start = window_end - pd.Timedelta(days=self.HISTORY_DAYS)

        store_df = self._generate_stores(num_stores, window_start)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(num_sales, store_df, window_start, window_end)
        return store_df, sales_df, warehouse_df

    def _generate_stores(self, num_stores, window_start):
        rng = self.rng
        brands = rng.choice(self.BRAND_NAMES, size=num_stores).tolist()
        missing_roll = rng.random(num_stores)
        for i in range(num_stores):
            if missing_roll[i] < self.MISSING_BRAND_RATE:
                brands[i] = None if i % 2 == 0 else ""

        domains = rng.choice(
            self.PRIVATE_DOMAIN_TYPES, size=num_stores, p=self.PRIVATE_DOMAIN_PROBS
        ).tolist()
        value_types = rng.choice(
            self.VALUE_TYPES, size=num_stores, p=self.VALUE_TYPE_PROBS
        ).tolist()
        org_paths = rng.choice(self.ORG_PATHS, size=num_stores).tolist()

        # Guarantee at least one qualifying high-value store.
        domains[0] = "Headquarters Direct"
        value_types[0] = "High"

        # Opening dates always precede the sales window.
        offsets = rng.integers(60, 900, size=num_stores)
        openings = [window_start - pd.Timedelta(days=int(d)) for d in offsets]

        return pd.DataFrame(
            {
                "store_key": [f"SK{i:05d}" for i in range(num_stores)],
                "store_id": [f"S{i:05d}" for i in range(num_stores)],
                "brand_name": brands,
                "org_path": org_paths,
                "private_domain_type": domains,
                "a_value_type": value_types,
                "opening_date": pd.to_datetime(openings),
            }
        )

    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": list(self.WAREHOUSES.keys()),
                "git_repo": list(self.WAREHOUSES.values()),
            }
        )

    def _generate_sales(self, num_sales, store_df, window_start, window_end):
        columns = ["trans_date", "store_key", "amount", "biz_id"]
        if num_sales == 0:
            return pd.DataFrame(columns=columns)

        rng = self.rng
        num_stores = len(store_df)
        store_keys = store_df["store_key"].tolist()
        openings = pd.to_datetime(store_df["opening_date"]).tolist()
        span_days = (window_end - window_start).days

        # Every store gets at least one transaction (first rows, round-robin),
        # the remaining rows are assigned randomly.
        store_pos = np.empty(num_sales, dtype=int)
        head = min(num_stores, num_sales)
        store_pos[:head] = np.arange(head)
        if num_sales > head:
            store_pos[head:] = rng.integers(0, num_stores, size=num_sales - head)

        biz_ids = list(self.WAREHOUSES.keys())
        biz = [biz_ids[k] for k in rng.integers(0, len(biz_ids), size=num_sales)]
        offsets = rng.integers(0, span_days + 1, size=num_sales)
        dates = [window_start + pd.Timedelta(days=int(o)) for o in offsets]
        amounts = np.round(
            rng.uniform(self.AMOUNT_RANGE[0], self.AMOUNT_RANGE[1], size=num_sales), 2
        ).astype(float)

        # Inject dirty records only after the first clean row per store,
        # so that the qualifying store always keeps valid data.
        for i in range(num_stores, num_sales):
            roll = rng.random()
            if roll < 0.03:
                amounts[i] = np.nan  # NULL amount
            elif roll < 0.06:
                amounts[i] = -round(float(rng.uniform(0.0, 50.0)), 2)  # non-positive amount
            elif roll < 0.09:
                # transaction before store opening date
                dates[i] = openings[store_pos[i]] - pd.Timedelta(days=int(rng.integers(1, 30)))

        # Inject duplicates by overwriting some clean rows with copies of other
        # clean rows (same biz_id + trans_date + store), keeping the row count
        # exactly equal to num_sales.
        if num_sales > num_stores:
            candidate_idx = np.arange(num_stores, num_sales)
            n_dup = int(round(self.DUPLICATE_RATE * num_sales))
            n_dup = min(n_dup, candidate_idx.size - 1)
            if n_dup > 0:
                targets = rng.choice(candidate_idx, size=n_dup, replace=False)
                sources = rng.choice(candidate_idx, size=n_dup, replace=True)
                for t, s in zip(targets, sources):
                    if t == s:
                        continue
                    dates[t] = dates[s]
                    store_pos[t] = store_pos[s]
                    amounts[t] = amounts[s]
                    biz[t] = biz[s]

        sales = pd.DataFrame(
            {
                "trans_date": pd.to_datetime(dates),
                "store_key": [store_keys[k] for k in store_pos],
                "amount": amounts,
                "biz_id": biz,
            }
        )

        order = rng.permutation(len(sales))
        sales = sales.iloc[order].reset_index(drop=True)
        return sales[columns]
