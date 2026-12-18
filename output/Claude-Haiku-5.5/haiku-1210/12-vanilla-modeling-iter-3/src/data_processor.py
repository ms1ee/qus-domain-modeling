"""Data integration, cleansing, feature engineering, RFM segmentation and
STL-style time-series decomposition for high-value store analytics."""
import copy
from datetime import datetime

import numpy as np
import pandas as pd

TARGET_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# Configurable RFM thresholds.
# Recency: lower days is better (score 3 when <= high).
# Frequency: average monthly transactions, higher is better (score 3 when >= high).
# Monetary: average monthly transaction amount, higher is better (score 3 when >= high).
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 30, "medium": 90},
    "frequency": {"high": 1.0, "medium": 0.5},
    "monetary": {"high": 1500.0, "medium": 500.0},
}

# Relative trend tolerance used to label value tags.
TREND_TOLERANCE = 0.02
MAX_SEASONAL_PERIOD = 12

# Keys are (R_score, F_score, M_score); a dimension is "high" only at score 3.
SEGMENT_NAMES = {
    (3, 3, 3): "High-Value Customer",
    (1, 3, 3): "Important Retention Customer",
    (3, 1, 3): "Important Development Customer",
    (1, 1, 3): "Important Recovery Customer",
    (3, 3, 1): "General Value Customer",
    (1, 3, 1): "General Retained Customer",
    (3, 1, 1): "General New Customer",
    (1, 1, 1): "General Development Customer",
}

REQUIRED_STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


def _stl_components(values):
    """Simplified STL-style decomposition returning (trend, seasonal, residual).

    Trend is a centered moving average, seasonal is the mean detrended value at
    each position within the period (centered to zero mean), and residual is what
    remains. Two backfitting iterations are performed. Series too short for a
    seasonal cycle get a zero seasonal component.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty, empty

    period = min(MAX_SEASONAL_PERIOD, n // 2)
    use_seasonal = period >= 2
    seasonal = np.zeros(n)
    trend = y.copy()
    positions = np.arange(n) % period if use_seasonal else None

    for _ in range(2):
        trend = (
            pd.Series(y - seasonal)
            .rolling(window=max(period, 1), center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        if use_seasonal:
            detrended = y - trend
            pattern = np.array(
                [detrended[positions == k].mean() for k in range(period)]
            )
            pattern = pattern - pattern.mean()
            seasonal = pattern[positions]

    residual = y - trend - seasonal
    return trend, seasonal, residual


def _trend_slope(trend):
    """Linear slope of a trend series (change per period)."""
    if len(trend) < 2:
        return 0.0
    x = np.arange(len(trend), dtype=float)
    return float(np.polyfit(x, np.asarray(trend, dtype=float), 1)[0])


def _score_higher_better(values, cfg):
    values = np.asarray(values, dtype=float)
    return np.where(
        values >= cfg["high"], 3, np.where(values >= cfg["medium"], 2, 1)
    ).astype(int)


def _score_lower_better(values, cfg):
    values = np.asarray(values, dtype=float)
    return np.where(
        values <= cfg["high"], 3, np.where(values <= cfg["medium"], 2, 1)
    ).astype(int)


class DataProcessor:
    """Runs the analytics pipeline on loaded store, sales and warehouse tables."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.rfm_thresholds = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables and validate their required columns."""
        for name, frame, required in (
            ("store_df", store_df, REQUIRED_STORE_COLUMNS),
            ("sales_df", sales_df, REQUIRED_SALES_COLUMNS),
            ("warehouse_df", warehouse_df, REQUIRED_WAREHOUSE_COLUMNS),
        ):
            if frame is None:
                raise ValueError(f"{name} must not be None")
            missing = [c for c in required if c not in frame.columns]
            if missing:
                raise ValueError(f"{name} is missing columns: {missing}")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded; call load_data first")

    # -------------------------------------------------------------- integration
    def data_integration(self):
        """Join store -> sales (store_key) -> warehouse (biz_id) and apply the
        conditional filters for High Value stores with allowed private domain types."""
        self._check_loaded()
        joined = self.store_df.merge(self.sales_df, on="store_key", how="inner")
        joined = joined.merge(self.warehouse_df, on="biz_id", how="inner")
        mask = (
            (joined["a_value_type"] == TARGET_VALUE_TYPE)
            & (joined["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        )
        return joined[mask].reset_index(drop=True)

    # ---------------------------------------------------------------- cleansing
    def _cleanse(self, df):
        """Missing value handling, outlier filtering and deduplication."""
        out = df.copy()

        brand = out["brand_name"]
        missing_brand = brand.isna() | (brand.astype(str).str.strip() == "")
        out["brand_name"] = brand.where(~missing_brand, DEFAULT_BRAND)

        out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
        out["trans_date"] = pd.to_datetime(out["trans_date"])
        out["opening_date"] = pd.to_datetime(out["opening_date"])

        out = out[out["amount"].notna()]
        out = out[out["amount"] > 0]
        out = out[out["trans_date"] >= out["opening_date"]]

        # Keep the latest record per composite key (first row sorted by trans_date desc).
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        out = out.sort_index()
        return out.reset_index(drop=True)

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days to today), frequency and monetary, where
        frequency and monetary are averages per month."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        grouped = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                count=("amount", "size"),
                total=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now().date())
        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)

        rfm = pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": (now - grouped["last_date"]).dt.days.astype(int),
                "frequency": (grouped["count"] / months).round(4),
                "monetary": (grouped["total"] / months).round(2),
            }
        )
        return rfm[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------- time series STL
    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount.

        Output per store: trend (slope of the trend component per month),
        seasonal (amplitude of the seasonal component), residual (mean absolute
        residual).
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d["month"] = d["trans_date"].dt.to_period("M")

        monthly = d.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            s = series.droplevel(0)
            full_index = pd.period_range(s.index.min(), s.index.max(), freq="M")
            s = s.reindex(full_index, fill_value=0.0)
            trend, seasonal, residual = _stl_components(s.to_numpy())
            rows.append(
                {
                    "store_id": store_id,
                    "trend": round(_trend_slope(trend), 4),
                    "seasonal": round(float(seasonal.max() - seasonal.min()), 4),
                    "residual": round(float(np.mean(np.abs(residual))), 4),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store with a value_tag from RFM monetary level and STL trend.

        - Growth High Value: trend is positive (relative to monetary level above tolerance).
        - Stable High Value: trend is flat within tolerance.
        - Potential High Value: trend is declining beyond tolerance.
        """
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and len(decomp_df) > 0:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
        base["trend"] = base["trend"].fillna(0.0)

        relative = base["trend"] / np.maximum(base["monetary"].astype(float), 1.0)
        conditions = [
            relative > TREND_TOLERANCE,
            relative >= -TREND_TOLERANCE,
        ]
        choices = ["Growth High Value", "Stable High Value"]
        tags = np.select(conditions, choices, default="Potential High Value")
        return pd.DataFrame({"store_id": base["store_id"], "value_tag": tags})

    # ------------------------------------------------------ RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3, 3 = best tier) and segment."""
        out = rfm_df.copy()
        if len(out) == 0:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        t = self.rfm_thresholds
        out["R_score"] = _score_lower_better(out["recency"], t["recency"])
        out["F_score"] = _score_higher_better(out["frequency"], t["frequency"])
        out["M_score"] = _score_higher_better(out["monetary"], t["monetary"])
        out["segment"] = [
            SEGMENT_NAMES[(int(r), int(f), int(m))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out.reset_index(drop=True)

    # ------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per cleansed transaction."""
        self._check_loaded()
        integrated = self.data_integration()
        clean = self._cleanse(integrated)

        if clean.empty:
            result = clean
            for col in PROCESSED_EXTRA_COLUMNS:
                result[col] = pd.Series(dtype=object)
            return result

        rfm = self.calculate_rfm_metrics(clean)
        seg = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(clean)
        tags = self.generate_value_tags(seg, decomp)

        result = clean.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={dt}"
            for repo, sid, dt in zip(result["git_repo"], result["store_id"], dates)
        ]
        return result.reset_index(drop=True)
