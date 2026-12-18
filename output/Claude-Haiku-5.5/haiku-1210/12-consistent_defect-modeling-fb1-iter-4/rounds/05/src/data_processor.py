"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

# The PRD uses both 'High' (section 2.1) and 'High Value' (overview) to denote
# high-value stores; both spellings are accepted.
HIGH_VALUE_TYPES = ("High", "High Value")
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# Configurable industry-style thresholds.
RFM_CONFIG = {
    # Recency in days: <= high -> score 3, <= medium -> score 2, otherwise 1.
    "recency_days": {"high": 30, "medium": 90},
    # Frequency (average monthly transactions): >= high -> 3, >= medium -> 2, otherwise 1.
    "frequency": {"high": 4.0, "medium": 1.0},
    # Monetary (average monthly amount): >= high -> 3, >= medium -> 2, otherwise 1.
    "monetary": {"high": 10000.0, "medium": 2000.0},
}

# Recency (days) under which a store is considered active for value tagging.
ACTIVE_RECENCY_DAYS = 90

# Key: (R is high, F is high, M is high)
# Ordered as in the interface: the eight combinations (R,F,M) =
# 111, 011, 101, 001, 110, 010, 100, 000.
SEGMENT_NAMES = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}

BASE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "trans_date",
    "amount",
    "biz_id",
    "git_repo",
]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_ADDED_COLUMNS = ["R_score", "F_score", "M_score", "segment"]
SEGMENT_OUTPUT_COLUMNS = RFM_COLUMNS + SEGMENT_ADDED_COLUMNS
PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Runs the full analytics pipeline on loaded store/sales/warehouse tables."""

    def __init__(self):
        self.store_df = pd.DataFrame()
        self.sales_df = pd.DataFrame()
        self.warehouse_df = pd.DataFrame()

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    def _clean_stores(self):
        stores = self.store_df.copy()
        if stores.empty:
            return stores
        if "brand_name" not in stores.columns:
            stores["brand_name"] = DEFAULT_BRAND
        stores["brand_name"] = stores["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        mask = (stores["a_value_type"].isin(HIGH_VALUE_TYPES)) & (
            stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        )
        return stores[mask].copy()

    def _clean_sales(self):
        sales = self.sales_df.copy()
        if sales.empty:
            return sales
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]
        return sales.copy()

    def _deduplicate(self, df):
        if df.empty:
            return df
        ordered = df.sort_values("trans_date", ascending=False, kind="mergesort")
        return ordered.drop_duplicates(subset=DEDUP_KEYS, keep="first")

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        stores = self._clean_stores()
        sales = self._clean_sales()
        if stores.empty or sales.empty or self.warehouse_df.empty:
            return pd.DataFrame(columns=BASE_COLUMNS)

        merged = sales.merge(stores, on="store_key", how="inner")
        # Outlier filter: transactions before the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates("biz_id")
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        merged = self._deduplicate(merged)
        if merged.empty:
            return pd.DataFrame(columns=BASE_COLUMNS)
        return merged[BASE_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Per store: recency (days since last transaction until now),
        frequency (transactions per month), monetary (amount per month)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                cnt=("amount", "size"),
                total=("amount", "sum"),
            )
            .reset_index()
        )

        now = datetime.now()
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"].values,
                "recency": recency.astype(int).values,
                "frequency": (agg["cnt"] / months).astype(float).values,
                "monetary": (agg["total"] / months).astype(float).values,
            },
            columns=RFM_COLUMNS,
        )
        return result

    # ------------------------------------------------------------------ #
    # Time-series decomposition
    # ------------------------------------------------------------------ #
    @staticmethod
    def _stl_last_components(values, months, period=12):
        """Simplified STL-style decomposition (numpy/pandas only).

        Trend: centred moving average over one seasonal period, smoothed.
        Seasonal: mean detrended value per calendar month (only when at least
        two full periods are available), centred to zero mean.
        Residual: y - trend - seasonal.
        Returns the latest (trend, seasonal, residual) values.
        """
        y = np.asarray(values, dtype=float)
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0

        window = max(1, min(period, n))
        trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean()
        trend = trend.rolling(window=3, center=True, min_periods=1).mean().values

        detrended = y - trend
        seasonal = np.zeros(n)
        if n >= 2 * period:
            pattern = pd.Series(detrended).groupby(np.asarray(months)).mean()
            pattern = pattern - pattern.mean()
            seasonal = np.array([float(pattern.get(int(m), 0.0)) for m in months])

        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """Per store STL-style decomposition of monthly transaction amounts."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data["month"] = data["trans_date"].dt.to_period("M")
        monthly = data.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            s = series.droplevel(0)
            idx = pd.period_range(s.index.min(), s.index.max(), freq="M")
            s = s.reindex(idx, fill_value=0.0).astype(float)
            months = np.array([p.month for p in idx])
            trend, seasonal, residual = self._stl_last_components(s.values, months)
            rows.append((store_id, trend, seasonal, residual))

        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM recency with STL trend to label each store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "recency"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        if "trend" not in base.columns:
            base["trend"] = 0.0
        base["trend"] = base["trend"].fillna(0.0)

        active = base["recency"] <= ACTIVE_RECENCY_DAYS
        growing = base["trend"] > 0
        conditions = [active & growing, active]
        choices = ["Growth High Value", "Stable High Value"]
        base["value_tag"] = np.select(conditions, choices, default="Potential High Value")
        return base[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers (3 = best) and assign one of 8 segments.

        Adds R_score, F_score, M_score and segment columns; all input columns
        are kept.
        """
        if rfm_df is None or rfm_df.empty:
            base_cols = list(rfm_df.columns) if rfm_df is not None else []
            cols = base_cols + [c for c in RFM_COLUMNS if c not in base_cols]
            cols = cols + [c for c in SEGMENT_ADDED_COLUMNS if c not in cols]
            return pd.DataFrame(columns=cols)

        df = rfm_df.copy()
        rc = RFM_CONFIG["recency_days"]
        fc = RFM_CONFIG["frequency"]
        mc = RFM_CONFIG["monetary"]

        df["R_score"] = np.select(
            [df["recency"] <= rc["high"], df["recency"] <= rc["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        df["F_score"] = np.select(
            [df["frequency"] >= fc["high"], df["frequency"] >= fc["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        df["M_score"] = np.select(
            [df["monetary"] >= mc["high"], df["monetary"] >= mc["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        df["segment"] = [
            SEGMENT_NAMES[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        return df.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the complete pipeline; returns one row per transaction."""
        base = self.data_integration()
        if base.empty:
            return pd.DataFrame(columns=BASE_COLUMNS + PROCESSED_EXTRA_COLUMNS)

        metric_input = base[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = base.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            "repo://{}/detail?store_id={}&date={}".format(
                repo, store_id, pd.Timestamp(d).strftime("%Y-%m-%d")
            )
            for repo, store_id, d in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return result
