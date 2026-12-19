"""Simulated multi-source data generator for high-value retail store analytics."""

import numpy as np
import pandas as pd

BRANDS = ["Luxe Atelier", "Aurora Jewelry", "Maison Verde", "Velvet Timepiece", "Noble Cosmetics"]
PRIVATE_DOMAIN_TYPES = ["WeChat Mini Program", "Member Community", "Live Streaming Room", "Official Account"]
REGIONS = ["North", "South", "East", "West"]
NUM_WAREHOUSES = 5


class DataGenerator:
    """Generates simulated store dimension, sales detail and warehouse tables."""

    def __init__(self, seed=42):
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def generate_all_data(self, num_stores, num_sales):
        """Return (store_df, sales_df, warehouse_df) as pandas DataFrames."""
        num_stores = max(1, int(num_stores))
        num_sales = max(0, int(num_sales))
        rng = self.rng
        today = pd.Timestamp.now().normalize()

        # ---------- store dimension table ----------
        idx = np.arange(num_stores)
        store_key = idx + 1
        store_id = np.array([f"S{1000 + k:05d}" for k in store_key], dtype=object)

        brand = np.array([BRANDS[rng.integers(len(BRANDS))] for _ in idx], dtype=object)
        brand_mask = rng.random(num_stores) < 0.05
        brand[brand_mask] = None  # simulated missing brand names

        org_path = np.array(
            [
                f"{REGIONS[i % len(REGIONS)]}/City{rng.integers(1, 20)}/District{rng.integers(1, 10)}"
                for i in idx
            ],
            dtype=object,
        )
        private_domain = np.array(
            [PRIVATE_DOMAIN_TYPES[rng.integers(len(PRIVATE_DOMAIN_TYPES))] for _ in idx], dtype=object
        )
        # Alternate value types so that roughly half of the stores are high value
        a_value_type = np.where(idx % 2 == 0, "High Value", "Normal Value")
        opening_offset = rng.integers(400, 1001, size=num_stores)
        opening_date = today - pd.to_timedelta(opening_offset, unit="D")

        store_df = pd.DataFrame(
            {
                "store_key": store_key,
                "store_id": store_id,
                "brand_name": brand,
                "org_path": org_path,
                "private_domain_type": private_domain,
                "a_value_type": a_value_type,
                "opening_date": pd.to_datetime(opening_date),
            }
        )

        # ---------- warehouse information table ----------
        biz_ids = np.array([f"BG{j:03d}" for j in range(NUM_WAREHOUSES)], dtype=object)
        git_repo = np.array([f"wh-repo-{j:02d}" for j in range(NUM_WAREHOUSES)], dtype=object)
        warehouse_df = pd.DataFrame({"biz_id": biz_ids, "git_repo": git_repo})

        # ---------- sales detail table ----------
        if num_sales > 0:
            s_idx = rng.integers(0, num_stores, size=num_sales)
            opening_arr = pd.to_datetime(store_df["opening_date"]).values[s_idx]
            span_days = (today.to_datetime64() - opening_arr) / np.timedelta64(1, "D")
            span_days = np.maximum(span_days, 1.0)
            offsets = np.floor(rng.random(num_sales) * span_days).astype(np.int64)
            trans_arr = opening_arr + offsets.astype("timedelta64[D]")

            amount = np.round(rng.lognormal(mean=5.5, sigma=0.6, size=num_sales), 2).astype(float)
            r = rng.random(num_sales)
            # Simulated dirty data for cleansing
            amount[r < 0.03] = np.nan                                  # NULL amounts
            neg_mask = (r >= 0.03) & (r < 0.06)
            amount[neg_mask] = -amount[neg_mask]                       # negative amounts
            zero_mask = (r >= 0.06) & (r < 0.07)
            amount[zero_mask] = 0.0                                    # zero amounts
            early_mask = (r >= 0.07) & (r < 0.10)
            trans_arr[early_mask] = opening_arr[early_mask] - np.timedelta64(5, "D")  # before opening

            sales_df = pd.DataFrame(
                {
                    "trans_date": pd.to_datetime(trans_arr),
                    "store_key": store_key[s_idx],
                    "amount": amount,
                    "biz_id": rng.choice(biz_ids, size=num_sales),
                }
            )
        else:
            sales_df = pd.DataFrame(columns=["trans_date", "store_key", "amount", "biz_id"])

        return store_df, sales_df, warehouse_df
