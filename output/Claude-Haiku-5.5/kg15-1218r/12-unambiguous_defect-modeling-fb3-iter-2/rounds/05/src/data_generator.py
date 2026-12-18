"""Simulated multi-source data generator for high-value retail store analytics.

Produces three pandas DataFrames that mimic the store dimension table,
the sales detail table and the warehouse information table described in the PRD.
Some deliberate data-quality issues (missing brands, NULL amounts, non-positive
amounts, pre-opening transactions and duplicate rows) are injected so that the
cleansing logic of the data processor has real work to do.
"""

import numpy as np
import pandas as pd


STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]

SALES_COLUMNS = ["trans_date", "store_key", "biz_id", "amount"]

WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

# Must match data_processor.RELEVANT_PRIVATE_DOMAIN_TYPES.
RELEVANT_PRIVATE_DOMAIN_TYPES = ("Membership", "Private Domain")
HIGH_VALUE_TYPE = "High Value"


class DataGenerator:
    """Generates simulated store, sales and warehouse tables."""

    BRAND_NAMES = [
        "Luxe Atelier",
        "Maison Orient",
        "Aurora Jewelry",
        "Velvet Crest",
        "Noble Timber",
    ]
    ORG_PATHS = [
        "Group/East/Shanghai",
        "Group/East/Hangzhou",
        "Group/North/Beijing",
        "Group/South/Shenzhen",
        "Group/West/Chengdu",
    ]
    # Index 0 and 1 ("Membership", "Private Domain") are the relevant types.
    PRIVATE_DOMAIN_TYPES = ["Membership", "Private Domain", "Mini Program", "Community"]
    BIZ_IDS = ["BIZ001", "BIZ002", "BIZ003", "BIZ004", "BIZ005"]

    SALES_WINDOW_DAYS = 365
    MIN_OPENING_AGE_DAYS = 180
    MAX_OPENING_AGE_DAYS = 900

    # Share of random sales routed to relevant high-value stores once every
    # such store has received its first transaction.
    RELEVANT_SALES_SHARE = 0.8

    NULL_AMOUNT_RATE = 0.03
    NON_POSITIVE_RATE = 0.03
    PRE_OPENING_RATE = 0.03
    DUPLICATE_RATE = 0.05
    MISSING_BRAND_RATE = 0.15

    def __init__(self):
        self._rng = np.random.default_rng(42)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = int(num_stores)
        num_sales = int(num_sales)
        if num_stores <= 0:
            raise ValueError("num_stores must be a positive integer")
        if num_sales < 0:
            raise ValueError("num_sales must be a non-negative integer")

        end_date = pd.Timestamp.now().normalize() - pd.Timedelta(days=1)
        store_df = self._generate_stores(num_stores, end_date)
        warehouse_df = self._generate_warehouses()
        sales_df = self._generate_sales(store_df, num_sales, end_date)
        return store_df, sales_df, warehouse_df

    # ------------------------------------------------------------------
    # Store dimension table
    # ------------------------------------------------------------------
    def _generate_stores(self, num_stores, end_date):
        rows = []
        for i in range(num_stores):
            opening_age = int(
                self._rng.integers(self.MIN_OPENING_AGE_DAYS, self.MAX_OPENING_AGE_DAYS + 1)
            )
            opening_date = end_date - pd.Timedelta(days=opening_age)
            if self._rng.random() < self.MISSING_BRAND_RATE:
                brand = None
            else:
                brand = self.BRAND_NAMES[i % len(self.BRAND_NAMES)]
            rows.append(
                {
                    "store_key": f"SK{i + 1:05d}",
                    "store_id": f"ST{i + 1:05d}",
                    "brand_name": brand,
                    "org_path": self.ORG_PATHS[i % len(self.ORG_PATHS)],
                    "private_domain_type": self.PRIVATE_DOMAIN_TYPES[
                        i % len(self.PRIVATE_DOMAIN_TYPES)
                    ],
                    "a_value_type": HIGH_VALUE_TYPE if i % 2 == 0 else "Standard Value",
                    "opening_date": opening_date,
                }
            )
        store_df = pd.DataFrame(rows, columns=STORE_COLUMNS)
        store_df["opening_date"] = pd.to_datetime(store_df["opening_date"])
        return store_df

    # ------------------------------------------------------------------
    # Warehouse information table
    # ------------------------------------------------------------------
    def _generate_warehouses(self):
        return pd.DataFrame(
            {
                "biz_id": list(self.BIZ_IDS),
                "git_repo": [f"retail-dw/warehouse-{biz}" for biz in self.BIZ_IDS],
            },
            columns=WAREHOUSE_COLUMNS,
        )

    # ------------------------------------------------------------------
    # Sales detail table
    # ------------------------------------------------------------------
    def _generate_sales(self, store_df, num_sales, end_date):
        if num_sales == 0 or store_df.empty:
            return pd.DataFrame(columns=SALES_COLUMNS)

        store_keys = store_df["store_key"].tolist()
        openings = dict(zip(store_df["store_key"], store_df["opening_date"]))
        window_start = end_date - pd.Timedelta(days=self.SALES_WINDOW_DAYS)

        # Stores that are high-value and have a relevant private domain type.
        relevant_keys = [
            key
            for key, ptype, vtype in zip(
                store_df["store_key"],
                store_df["private_domain_type"],
                store_df["a_value_type"],
            )
            if vtype == HIGH_VALUE_TYPE and ptype in RELEVANT_PRIVATE_DOMAIN_TYPES
        ]

        rows = []
        for i in range(num_sales):
            if i < len(relevant_keys):
                # Guarantee every relevant store gets at least one transaction.
                key = relevant_keys[i]
            elif relevant_keys and self._rng.random() < self.RELEVANT_SALES_SHARE:
                key = relevant_keys[int(self._rng.integers(len(relevant_keys)))]
            else:
                key = store_keys[int(self._rng.integers(len(store_keys)))]

            start = max(openings[key], window_start)
            span = max((end_date - start).days, 0)
            trans_date = start + pd.Timedelta(days=int(self._rng.integers(0, span + 1)))
            amount = round(float(self._rng.uniform(20.0, 1200.0)), 2)
            biz = self.BIZ_IDS[int(self._rng.integers(len(self.BIZ_IDS)))]
            rows.append([trans_date, key, biz, amount])

        sales_df = pd.DataFrame(rows, columns=SALES_COLUMNS)
        sales_df["trans_date"] = pd.to_datetime(sales_df["trans_date"])
        sales_df["amount"] = sales_df["amount"].astype(float)
        sales_df = self._inject_noise(sales_df, openings)
        return sales_df[SALES_COLUMNS].reset_index(drop=True)

    def _pick(self, n, rate):
        k = int(round(n * rate))
        if k <= 0:
            return np.array([], dtype=int)
        return self._rng.choice(n, size=min(k, n), replace=False)

    def _inject_noise(self, sales_df, openings):
        sales_df = sales_df.copy().reset_index(drop=True)
        n = len(sales_df)
        if n == 0:
            return sales_df

        # NULL amounts (removed later by the cleansing step)
        null_idx = self._pick(n, self.NULL_AMOUNT_RATE)
        sales_df.loc[null_idx, "amount"] = np.nan

        # Non-positive amounts (outliers)
        nonpos_idx = self._pick(n, self.NON_POSITIVE_RATE)
        sales_df.loc[nonpos_idx, "amount"] = -12.5

        # Transactions dated before the store opening date (outliers)
        pre_idx = self._pick(n, self.PRE_OPENING_RATE)
        if len(pre_idx) > 0:
            base = pd.to_datetime(sales_df.loc[pre_idx, "store_key"].map(openings))
            sales_df.loc[pre_idx, "trans_date"] = base - pd.Timedelta(days=15)

        # Duplicate records sharing the composite key (biz_id, trans_date, store_id)
        dup_idx = self._pick(n, self.DUPLICATE_RATE)
        if len(dup_idx) > 0:
            dups = sales_df.iloc[dup_idx].copy()
            dups["amount"] = dups["amount"] + 1.0
            sales_df = pd.concat([sales_df, dups], ignore_index=True)

        sales_df = sales_df.sample(frac=1.0, random_state=7).reset_index(drop=True)
        return sales_df
