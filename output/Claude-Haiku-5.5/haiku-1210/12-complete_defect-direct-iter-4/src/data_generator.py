"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames:
    store_df     : store dimension table
    sales_df     : sales detail table
    warehouse_df : warehouse information table
"""

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
NORMAL_VALUE_TYPE = "Normal Value"

BRANDS = [
    "Luxora",
    "Maison Verde",
    "Aurelia",
    "Noble Crest",
    "Velvet Oak",
    "Lumiere",
]

REGIONS = {
    "East China": ["Shanghai", "Hangzhou", "Nanjing"],
    "South China": ["Guangzhou", "Shenzhen", "Xiamen"],
    "North China": ["Beijing", "Tianjin", "Jinan"],
    "West China": ["Chengdu", "Chongqing", "Xian"],
}

PRIVATE_DOMAIN_TYPES = [
    "WeChat Mini Program",
    "Official Account",
    "Mobile App",
    "Enterprise WeChat",
]

BUSINESS_GROUPS = ["BG001", "BG002", "BG003", "BG004", "BG005"]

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


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    OPENING_START = pd.Timestamp("2015-01-01")
    OPENING_END = pd.Timestamp("2022-12-31")

    def __init__(self, seed=42, high_value_ratio=0.6, dirty_ratio=0.08,
                 amount_range=(50.0, 3000.0)):
        """
        Args:
            seed: random seed for reproducible simulated data.
            high_value_ratio: probability a generated store is 'High Value'.
            dirty_ratio: share of sales rows with injected data-quality issues
                (missing amount, non-positive amount, date before opening);
                the same share of duplicate rows is also appended.
            amount_range: (min, max) of generated transaction amounts.
        """
        self.seed = seed
        self.high_value_ratio = high_value_ratio
        self.dirty_ratio = dirty_ratio
        self.amount_range = amount_range
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Generate all simulated tables.

        Args:
            num_stores: number of stores in the store dimension table.
            num_sales: number of base sales records (before injected
                duplicates).

        Returns:
            (store_df, sales_df, warehouse_df)
        """
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores < 1:
            raise ValueError("num_stores must be at least 1")
        if num_sales < 0:
            raise ValueError("num_sales must be non-negative")

        store_df = self._generate_store_table(num_stores)
        warehouse_df = self._generate_warehouse_table()
        sales_df = self._generate_sales_table(store_df, num_sales)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Table generators
    # ------------------------------------------------------------------
    def _generate_store_table(self, num_stores):
        span_days = (self.OPENING_END - self.OPENING_START).days
        regions = list(REGIONS.keys())
        rows = []
        for i in range(1, num_stores + 1):
            region = regions[int(self.rng.integers(len(regions)))]
            cities = REGIONS[region]
            city = cities[int(self.rng.integers(len(cities)))]
            opening = self.OPENING_START + pd.Timedelta(
                days=int(self.rng.integers(0, span_days + 1))
            )
            if self.rng.random() < 0.1:
                brand = None  # simulated missing brand name
            else:
                brand = BRANDS[int(self.rng.integers(len(BRANDS)))]
            # Store 1 is always high value so that the pipeline has data.
            is_high = (i == 1) or (self.rng.random() < self.high_value_ratio)
            rows.append({
                "store_key": i,
                "store_id": f"S{i:05d}",
                "brand_name": brand,
                "org_path": f"{region} > {city} > Mall {i:03d}",
                "private_domain_type": PRIVATE_DOMAIN_TYPES[
                    int(self.rng.integers(len(PRIVATE_DOMAIN_TYPES)))
                ],
                "a_value_type": HIGH_VALUE_TYPE if is_high else NORMAL_VALUE_TYPE,
                "opening_date": opening,
            })
        df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        return df

    def _generate_warehouse_table(self):
        rows = [
            {"biz_id": bg, "git_repo": f"retail-ops/warehouse-{bg.lower()}"}
            for bg in BUSINESS_GROUPS
        ]
        return pd.DataFrame(rows, columns=WAREHOUSE_COLUMNS)

    def _generate_sales_table(self, store_df, num_sales):
        now = pd.Timestamp.now().normalize()
        keys = store_df["store_key"].tolist()
        openings = [pd.Timestamp(d) for d in store_df["opening_date"].tolist()]
        d = self.dirty_ratio
        records = []

        for _ in range(num_sales):
            idx = int(self.rng.integers(len(keys)))
            open_date = openings[idx]
            span = max((now - open_date).days, 1)
            trans_date = open_date + pd.Timedelta(
                days=int(self.rng.integers(0, span + 1))
            )
            amount = round(float(self.rng.uniform(*self.amount_range)), 2)
            biz_id = BUSINESS_GROUPS[int(self.rng.integers(len(BUSINESS_GROUPS)))]

            roll = self.rng.random()
            if roll < d:
                amount = np.nan  # missing amount
            elif roll < 2 * d:
                amount = -amount  # abnormal non-positive amount
            elif roll < 3 * d:
                # transaction before the store opening date
                trans_date = open_date - pd.Timedelta(
                    days=int(self.rng.integers(1, 365))
                )

            records.append({
                "trans_date": trans_date,
                "store_key": keys[idx],
                "amount": amount,
                "biz_id": biz_id,
            })

        # Inject duplicate records to exercise deduplication.
        num_duplicates = int(num_sales * d) if records else 0
        for _ in range(num_duplicates):
            records.append(dict(records[int(self.rng.integers(len(records)))]))

        df = pd.DataFrame(records, columns=SALES_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        df = df.sort_values("trans_date").reset_index(drop=True)
        return df
