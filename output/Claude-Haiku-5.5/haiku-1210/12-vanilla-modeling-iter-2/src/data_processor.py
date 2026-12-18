"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
DEFAULT_BRAND_NAME = "Unknown Brand"
STL_PERIOD = 12
TREND_TOLERANCE_RATIO = 0.05

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["store_key", "biz_id", "trans_date", "amount"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]
RFM_INPUT_COLUMNS = ["store_id", "trans_date", "amount"]

# (R_high, F_high, M_high) -> segment name. A dimension counts as high only at score 3.
SEGMENT_MAP = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}


@dataclass
class RFMThreshold:
    """Configurable industry thresholds used for RFM scoring.

    Recency is in days (lower is better); frequency is average monthly
    transactions; monetary is average monthly transaction amount.
    """

    industry_profile: str = "default"
    recency_high_threshold: int = 30
    recency_low_threshold: int = 90
    frequency_high_threshold: float = 4.0
    frequency_low_threshold: float = 2.0
    monetary_high_threshold: float = 5000.0
    monetary_low_threshold: float = 1000.0


INDUSTRY_PROFILES = {
    "default": RFMThreshold(),
    "luxury": RFMThreshold(
        industry_profile="luxury",
        recency_high_threshold=60,
        recency_low_threshold=180,
        frequency_high_threshold=2.0,
        frequency_low_threshold=1.0,
        monetary_high_threshold=20000.0,
        monetary_low_threshold=5000.0,
    ),
    "fast_moving": RFMThreshold(
        industry_profile="fast_moving",
        recency_high_threshold=7,
        recency_low_threshold=30,
        frequency_high_threshold=10.0,
        frequency_low_threshold=4.0,
        monetary_high_threshold=3000.0,
        monetary_low_threshold=800.0,
    ),
}

PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _check_columns(df, required, name):
    if df is None:
        raise ValueError(f"{name} table is None")
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{name} table is missing columns: {missing}")


def _stl_decompose(values, period):
    """Simplified STL-style decomposition.

    Trend: centered moving average over one period.
    Seasonal: mean detrended value per position in the period, centered to zero mean
              (only when at least two full periods are available).
    Residual: value - trend - seasonal.
    statsmodels is not available, so this is a moving-average based approximation.
    """
    y = pd.Series(np.asarray(values, dtype=float))
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty, empty
    window = min(period, n)
    trend = y.rolling(window=window, center=True, min_periods=1).mean()
    trend_values = trend.to_numpy(dtype=float)

    if n >= 2 * period:
        detrended = y.to_numpy(dtype=float) - trend_values
        positions = np.arange(n) % period
        pattern = np.array(
            [detrended[positions == p].mean() for p in range(period)], dtype=float
        )
        pattern -= pattern.mean()
        seasonal = pattern[positions]
    else:
        seasonal = np.zeros(n)

    residual = y.to_numpy(dtype=float) - trend_values - seasonal
    return trend_values, seasonal, residual


class DataProcessor:
    """Runs cleansing, feature engineering, RFM segmentation and the full pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.thresholds = RFMThreshold()

    def set_industry_profile(self, profile_name):
        """Select a predefined industry threshold profile."""
        if profile_name not in INDUSTRY_PROFILES:
            raise ValueError(
                f"Unknown industry profile '{profile_name}'. "
                f"Available: {sorted(INDUSTRY_PROFILES)}"
            )
        self.thresholds = INDUSTRY_PROFILES[profile_name]

    def set_thresholds(self, thresholds):
        """Set a custom RFMThreshold instance."""
        if not isinstance(thresholds, RFMThreshold):
            raise TypeError("thresholds must be an RFMThreshold instance")
        self.thresholds = thresholds

    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables and validate their required columns."""
        _check_columns(store_df, STORE_COLUMNS, "store")
        _check_columns(sales_df, SALES_COLUMNS, "sales")
        _check_columns(warehouse_df, WAREHOUSE_COLUMNS, "warehouse")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.integrated_df = None

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded; call load_data() first")

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables.

        Steps:
          1. Fill missing brand names with 'Unknown Brand'.
          2. Keep only High Value stores in the allowed private domain types.
          3. Remove sales rows with NULL amount (or NULL trans_date).
          4. Join sales with stores on store_key and with warehouse on biz_id.
          5. Remove outliers: amount <= 0 or trans_date earlier than opening_date.
          6. Deduplicate on (biz_id, trans_date, store_id), keeping the latest record.
        """
        self._ensure_loaded()

        store = self.store_df.copy()
        store["brand_name"] = (
            store["brand_name"]
            .replace(r"^\s*$", np.nan, regex=True)
            .fillna(DEFAULT_BRAND_NAME)
        )
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[
            (store["a_value_type"].astype(str).str.strip() == HIGH_VALUE_TYPE)
            & (store["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        ]
        store = store.drop_duplicates(subset=["store_key"], keep="first")

        sales = self.sales_df.copy()
        if "store_id" in sales.columns:
            sales = sales.drop(columns=["store_id"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        warehouse = self.warehouse_df[WAREHOUSE_COLUMNS].drop_duplicates(subset=["biz_id"])

        merged = sales.merge(store, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering
        merged = merged[
            (merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])
        ]

        # Deduplication on composite key, keeping the latest record
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        merged = merged.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)

        self.integrated_df = merged
        return merged.copy()

    @staticmethod
    def _prepare_sales_frame(df):
        data = df[RFM_INPUT_COLUMNS].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["trans_date", "amount"])

    def calculate_rfm_metrics(self, df):
        """Compute per-store RFM metrics.

        recency: days from the store's last transaction to now (datetime.now()).
        months: (last trans_date - first trans_date).days / 30, at least 1.
        frequency: transaction count / months (average monthly transactions).
        monetary: total amount / months (average monthly transaction amount).
        """
        data = self._prepare_sales_frame(df)
        now = pd.Timestamp(datetime.now())
        records = []
        for store_id, group in data.groupby("store_id", sort=True):
            first_date = group["trans_date"].min()
            last_date = group["trans_date"].max()
            recency = max((now - last_date).days, 0)
            months = max((last_date - first_date).days / 30.0, 1.0)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            records.append(
                {
                    "store_id": store_id,
                    "recency": int(recency),
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(records, columns=["store_id", "recency", "frequency", "monetary"])

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount into trend, seasonal and residual.

        trend: net change of the trend component over the observed months.
        seasonal: seasonal component at the latest month.
        residual: residual component at the latest month.
        """
        data = self._prepare_sales_frame(df)
        records = []
        for store_id, group in data.groupby("store_id", sort=True):
            monthly = (
                group.set_index("trans_date")["amount"].resample("MS").sum().sort_index()
            )
            trend, seasonal, residual = _stl_decompose(monthly.to_numpy(dtype=float), STL_PERIOD)
            records.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1] - trend[0]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(records, columns=["store_id", "trend", "seasonal", "residual"])

    def generate_value_tags(self, rfm_df, decomp_df):
        """Generate value_tag per store from RFM metrics and STL trend.

        Growth High Value: trend above the tolerance band.
        Potential High Value: trend below the negative tolerance band.
        Stable High Value: trend within the tolerance band.
        Tolerance = 5% of the store's average monthly amount.
        """
        base = rfm_df[["store_id", "monetary"]].copy()
        trend_part = decomp_df[["store_id", "trend"]].copy()
        merged = base.merge(trend_part, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(0.0).astype(float)
        tolerance = TREND_TOLERANCE_RATIO * merged["monetary"].abs().clip(lower=1.0)
        conditions = [merged["trend"] > tolerance, merged["trend"] < -tolerance]
        choices = ["Growth High Value", "Potential High Value"]
        merged["value_tag"] = np.select(conditions, choices, default="Stable High Value")
        return merged[["store_id", "value_tag"]].reset_index(drop=True)

    def rfm_segmentation(self, rfm_df):
        """Score R, F, M into tiers 1-3 (3 = best) and assign one of 8 segments.

        Recency: <= high threshold -> 3; > low threshold -> 1; otherwise 2.
        Frequency / Monetary: >= high threshold -> 3; < low threshold -> 1; otherwise 2.
        A dimension counts as high only at score 3.
        """
        t = self.thresholds
        result = rfm_df.copy()
        result["R_score"] = np.where(
            result["recency"] <= t.recency_high_threshold,
            3,
            np.where(result["recency"] > t.recency_low_threshold, 1, 2),
        ).astype(int)
        result["F_score"] = np.where(
            result["frequency"] >= t.frequency_high_threshold,
            3,
            np.where(result["frequency"] < t.frequency_low_threshold, 1, 2),
        ).astype(int)
        result["M_score"] = np.where(
            result["monetary"] >= t.monetary_high_threshold,
            3,
            np.where(result["monetary"] < t.monetary_low_threshold, 1, 2),
        ).astype(int)

        keys = zip(
            (result["R_score"] == 3).astype(int),
            (result["F_score"] == 3).astype(int),
            (result["M_score"] == 3).astype(int),
        )
        result["segment"] = [SEGMENT_MAP[(int(r), int(f), int(m))] for r, f, m in keys]
        return result

    def process_all(self):
        """Run the whole pipeline on the loaded data; one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=list(integrated.columns) + PROCESSED_EXTRA_COLUMNS)

        base = integrated[RFM_INPUT_COLUMNS]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_part = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = integrated.merge(seg_part, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d.strftime('%Y-%m-%d')}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        return result.reset_index(drop=True)
