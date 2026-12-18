"""Data extraction, cleansing, feature engineering and RFM segmentation.

Pipeline:
  load_data -> data_integration -> cleanse_data -> calculate_rfm_metrics /
  time_series_decomposition -> generate_value_tags / rfm_segmentation ->
  process_all (merged, one row per transaction with detail links)
"""

from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPES = ("High Value", "High")
ALLOWED_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_UNKNOWN_BRAND = "Unknown Brand"

SEGMENT_MAP = {
    # (R_high, F_high, M_high) -> segment name
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}
SEGMENT_ORDER = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

GROWTH_RATIO = 1.05
POTENTIAL_RATIO = 0.95
LOW_FREQUENCY = 1.0

OUTPUT_COLUMNS = [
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
    "recency",
    "frequency",
    "monetary",
    "avg_monthly_amount",
    "segment",
    "value_tag",
    "detail_link",
]

INTEGRATED_COLUMNS = [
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


@dataclass
class RFMThreshold:
    """Configurable industry threshold for one RFM dimension.

    recency   : high_threshold / low_threshold are in weeks (lower is better).
                score 3 if weeks <= high_threshold, score 1 if weeks > low_threshold.
    frequency : average monthly transactions (higher is better).
                score 3 if value >= high_threshold, score 1 if value < low_threshold.
    monetary  : average monthly transaction amount (higher is better).
                score 3 if value >= high_threshold, score 1 if value < low_threshold.
    """

    dimension: str
    high_threshold: float
    low_threshold: float


DEFAULT_RFM_THRESHOLDS = [
    RFMThreshold("recency", 4.0, 12.0),
    RFMThreshold("frequency", 2.0, 0.5),
    RFMThreshold("monetary", 3000.0, 1000.0),
]


class DataProcessor:
    """Integrates, cleanses and analyses high-value store sales data."""

    SEASONAL_PERIOD = 12
    SEASONAL_SMOOTH_WINDOW = 7
    INNER_ITERATIONS = 2

    def __init__(self, thresholds=None):
        self.store_df = pd.DataFrame()
        self.sales_df = pd.DataFrame()
        self.warehouse_df = pd.DataFrame()

        source = thresholds if thresholds else DEFAULT_RFM_THRESHOLDS
        self.thresholds = {t.dimension: t for t in source}
        for default in DEFAULT_RFM_THRESHOLDS:
            self.thresholds.setdefault(default.dimension, default)

    # ------------------------------------------------------------------ #
    # 2.1 Extraction and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        """Store copies of the source tables with normalised data types."""
        stores = store_df.copy() if store_df is not None else pd.DataFrame()
        sales = sales_df.copy() if sales_df is not None else pd.DataFrame()
        warehouse = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

        if "opening_date" in stores.columns:
            stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        if "trans_date" in sales.columns:
            sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        if "amount" in sales.columns:
            sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        self.store_df = stores
        self.sales_df = sales
        self.warehouse_df = warehouse

    def data_integration(self):
        """Join store, sales and warehouse tables and keep high-value rows."""
        if self.store_df.empty or self.sales_df.empty or self.warehouse_df.empty:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)

        stores = self.store_df[
            self.store_df["a_value_type"].isin(HIGH_VALUE_TYPES)
            & self.store_df["private_domain_type"].isin(ALLOWED_DOMAIN_TYPES)
        ]
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])

        merged = self.sales_df.merge(stores, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="inner")
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # 2.2 Cleansing and deduplication
    # ------------------------------------------------------------------ #
    def cleanse_data(self, df):
        """Fill missing brands, drop NULL/invalid amounts and deduplicate."""
        if df is None:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)
        if df.empty:
            return df.copy()

        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        if "opening_date" in data.columns:
            data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")
        if "amount" in data.columns:
            data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        # Missing value handling: brand names.
        if "brand_name" in data.columns:
            brand = data["brand_name"].astype("object")
            blank = brand.isna() | brand.astype(str).str.strip().eq("")
            data["brand_name"] = brand.mask(blank, DEFAULT_UNKNOWN_BRAND)

        # Missing value handling: NULL amounts (and unusable dates).
        data = data[data["amount"].notna()]
        data = data[data["trans_date"].notna()]

        # Outlier filtering: non-positive amounts and transactions before opening.
        data = data[data["amount"] > 0]
        if "opening_date" in data.columns:
            opened = data["opening_date"]
            keep = opened.isna() | (data["trans_date"] >= opened)
            data = data[keep]

        # Deduplication: composite key, keep the first row of descending trans_date order.
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        return data.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # 2.3 Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency, monetary."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        now = pd.Timestamp(datetime.now())
        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            recency = max(0, int((now - last).days))
            months = max(1.0, (last - first).days / 30.0)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    def time_series_decomposition(self, df):
        """One row per store: trend, seasonal, residual of monthly average amounts."""
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            series = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .mean()
                .fillna(0.0)
            )
            values = series.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl(values)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    @classmethod
    def _stl(cls, y):
        """Simplified STL decomposition (loess-based) using numpy only."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty
        if n < 4:
            trend = np.full(n, float(np.mean(y)))
            seasonal = np.zeros(n)
            return trend, seasonal, y - trend - seasonal

        period = max(2, min(cls.SEASONAL_PERIOD, n // 2))
        trend = np.zeros(n)
        seasonal = np.zeros(n)
        for _ in range(cls.INNER_ITERATIONS):
            detrended = y - trend
            cycle = np.empty(n)
            for phase in range(period):
                cycle[phase::period] = cls._loess(
                    detrended[phase::period], cls.SEASONAL_SMOOTH_WINDOW
                )
            seasonal = cycle - cycle[:period].mean()
            deseasonal = y - seasonal
            trend = cls._loess(deseasonal, 2 * period + 1)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    @staticmethod
    def _loess(y, window):
        """Local linear regression with tricube weights."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n <= 2:
            return y.copy()
        k = min(n, max(3, int(window)))
        x = np.arange(n, dtype=float)
        fitted = np.empty(n)
        for i in range(n):
            dist = np.abs(x - i)
            idx = np.argsort(dist, kind="stable")[:k]
            d = dist[idx]
            dmax = d.max() + 1.0
            weights = (1.0 - (d / dmax) ** 3) ** 3
            sw = np.sqrt(weights)
            design = np.column_stack([np.ones(k), x[idx] - i])
            beta, *_ = np.linalg.lstsq(design * sw[:, None], y[idx] * sw, rcond=None)
            fitted[i] = beta[0]
        return fitted

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag from RFM metrics and STL trend."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "frequency", "monetary"]].copy().reset_index(drop=True)
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan
        base["trend"] = base["trend"].astype(float).fillna(base["monetary"].astype(float))

        monetary = base["monetary"].astype(float).to_numpy()
        trend = base["trend"].astype(float).to_numpy()
        frequency = base["frequency"].astype(float).to_numpy()

        safe_monetary = np.where(monetary > 0, monetary, 1.0)
        ratio = np.where(monetary > 0, trend / safe_monetary, 1.0)

        growth = ratio >= GROWTH_RATIO
        potential = (ratio < POTENTIAL_RATIO) | (frequency < LOW_FREQUENCY)
        tags = np.select(
            [growth, potential],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame(
            {"store_id": base["store_id"].to_numpy(), "value_tag": tags}, columns=cols
        )

    # ------------------------------------------------------------------ #
    # 2.4 RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-way segment label."""
        base_cols = ["store_id", "recency", "frequency", "monetary"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(
                columns=base_cols + ["R_score", "F_score", "M_score", "segment"]
            )

        out = rfm_df.copy().reset_index(drop=True)
        recency_weeks = out["recency"].astype(float) / 7.0

        out["R_score"] = self._score(recency_weeks, self.thresholds["recency"], lower_is_better=True)
        out["F_score"] = self._score(out["frequency"], self.thresholds["frequency"], lower_is_better=False)
        out["M_score"] = self._score(out["monetary"], self.thresholds["monetary"], lower_is_better=False)

        r_high = out["R_score"].eq(3).to_numpy()
        f_high = out["F_score"].eq(3).to_numpy()
        m_high = out["M_score"].eq(3).to_numpy()
        out["segment"] = [
            SEGMENT_MAP[(bool(r), bool(f), bool(m))]
            for r, f, m in zip(r_high, f_high, m_high)
        ]
        return out

    @staticmethod
    def _score(values, threshold, lower_is_better):
        v = np.asarray(values, dtype=float)
        if lower_is_better:
            conditions = [v <= threshold.high_threshold, v > threshold.low_threshold]
        else:
            conditions = [v >= threshold.high_threshold, v < threshold.low_threshold]
        return np.select(conditions, [3, 1], default=2).astype(int)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=OUTPUT_COLUMNS)

        cleaned = self.cleanse_data(integrated)
        if cleaned.empty:
            return pd.DataFrame(columns=OUTPUT_COLUMNS)

        metrics_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = cleaned.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        result["avg_monthly_amount"] = result["monetary"].astype(float).round(2)
        result["value_tag"] = result["value_tag"].fillna("Stable High Value")
        result["segment"] = result["segment"].fillna("General New Customer")

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + dates
        )

        result = result.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return result[OUTPUT_COLUMNS]
