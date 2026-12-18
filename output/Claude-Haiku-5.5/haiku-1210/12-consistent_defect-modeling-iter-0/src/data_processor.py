"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High"
TARGET_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
UNKNOWN_REPO = "UNKNOWN_REPO"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
STL_PERIOD = 12
TREND_TOLERANCE = 0.05  # relative trend change threshold for value tags

# Configurable industry thresholds.
# recency: weeks since last transaction (lower is better, score 3 when <= high)
# frequency: average monthly transactions (higher is better)
# monetary: average monthly transaction amount (higher is better)
RFM_THRESHOLDS = {
    "recency": {"high": 4, "medium": 12},
    "frequency": {"high": 1.0, "medium": 0.5},
    "monetary": {"high": 2000.0, "medium": 1000.0},
}

# Key: (R is high, F is high, M is high) where "high" means score 3.
RFM_SEGMENT_MAP = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]


def _stl_like_components(values):
    """Simplified STL-style decomposition using numpy/pandas only.

    Trend: centered moving average.
    Seasonal: mean detrended value per seasonal position (centered).
    Residual: remainder.
    Returns (trend_change, seasonal_last, residual_last) as floats, where
    trend_change is the net change of the trend component over the series.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0

    if n < 4:
        trend_series = y.copy()
        seasonal = np.zeros(n)
    else:
        period = STL_PERIOD if n >= 2 * STL_PERIOD else max(2, n // 2)
        window = period if period % 2 == 1 else period + 1
        trend_series = (
            pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()
        )
        detrended = y - trend_series
        positions = np.arange(n) % period
        pattern = np.array([detrended[positions == k].mean() for k in range(period)])
        pattern = pattern - pattern.mean()
        seasonal = pattern[positions]

    residual = y - trend_series - seasonal
    trend_change = trend_series[-1] - trend_series[0]
    return float(trend_change), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Runs the full analytics pipeline on loaded store, sales and warehouse tables."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self.rfm_thresholds = {k: dict(v) for k, v in RFM_THRESHOLDS.items()}
        self.segment_map = dict(RFM_SEGMENT_MAP)

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _ensure_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Filter, cleanse, join and deduplicate the loaded tables."""
        self._ensure_loaded()

        # Store dimension: fill missing brand names and filter high-value stores.
        stores = self._store_df.copy()
        brand = stores["brand_name"]
        empty_brand = brand.isna() | (brand.astype(str).str.strip() == "")
        stores.loc[empty_brand, "brand_name"] = DEFAULT_BRAND_NAME
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])
        store_mask = (stores["a_value_type"] == HIGH_VALUE_TYPE) & stores[
            "private_domain_type"
        ].isin(TARGET_PRIVATE_DOMAIN_TYPES)
        stores = stores[store_mask]
        store_cols = [
            "store_key",
            "brand_name",
            "org_path",
            "private_domain_type",
            "a_value_type",
            "opening_date",
        ]
        stores = stores[store_cols].drop_duplicates(subset=["store_key"])

        # Sales detail: remove NULL amounts, non-positive amounts, pre-opening dates.
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales = sales[sales["amount"] > 0]

        joined = sales.merge(stores, on="store_key", how="inner")
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Link to warehouse information by business group.
        warehouse = self._warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        joined = joined.merge(warehouse, on="biz_id", how="left")
        joined["git_repo"] = joined["git_repo"].fillna(UNKNOWN_REPO)

        # Deduplicate: keep the latest record per (biz_id, trans_date, store_id).
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        joined = joined.sort_values(DEDUP_KEYS, kind="mergesort").reset_index(drop=True)
        return joined

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    @staticmethod
    def _prepare_sales_frame(df):
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), average monthly frequency and monetary value."""
        if df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = self._prepare_sales_frame(df)
        now = pd.Timestamp(datetime.now())
        rows = []
        for store_id, g in data.groupby("store_id"):
            first = g["trans_date"].min()
            last = g["trans_date"].max()
            recency = max(int((now - last).days), 0)
            months = max((last - first).days / 30, 1.0)
            frequency = len(g) / months
            monetary = float(g["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount."""
        if df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = self._prepare_sales_frame(df)
        rows = []
        for store_id, g in data.groupby("store_id"):
            monthly = (
                g.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            )
            trend, seasonal, residual = _stl_like_components(monthly.to_numpy(dtype=float))
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary level and STL trend into a value_tag per store."""
        if rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        trend = merged["trend"].fillna(0.0).astype(float)
        monetary = merged["monetary"].astype(float)
        base = monetary.where(monetary > 0, 1.0)
        ratio = trend / base

        tags = np.select(
            [ratio > TREND_TOLERANCE, ratio < -TREND_TOLERANCE],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Add R/F/M scores (1-3) and the 8-way customer segment."""
        out = rfm_df.copy()
        t = self.rfm_thresholds
        weeks = out["recency"].astype(float) / 7.0
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        out["R_score"] = np.select(
            [weeks <= t["recency"]["high"], weeks <= t["recency"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        out["F_score"] = np.select(
            [freq >= t["frequency"]["high"], freq >= t["frequency"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        out["M_score"] = np.select(
            [mon >= t["monetary"]["high"], mon >= t["monetary"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        segments = [
            self.segment_map[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = segments
        return out

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        joined = self.data_integration()
        base_columns = list(joined.columns)
        extra_columns = [
            "recency",
            "frequency",
            "monetary",
            "segment",
            "value_tag",
            "detail_link",
        ]
        if joined.empty:
            return pd.DataFrame(columns=base_columns + extra_columns)

        metric_input = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        per_store = (
            segmented[["store_id", "recency", "frequency", "monetary", "segment"]]
            .merge(tags, on="store_id", how="left")
        )

        result = joined.merge(per_store, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d.strftime('%Y-%m-%d')}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        return result
