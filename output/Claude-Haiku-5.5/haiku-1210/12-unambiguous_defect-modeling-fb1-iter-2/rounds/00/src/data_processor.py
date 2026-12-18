"""Data integration, cleansing, RFM segmentation and time-series decomposition."""

from __future__ import annotations

import math
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_LABEL = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
RELEVANT_PRIVATE_DOMAIN_TYPES = ("Mini Program", "Official Account", "Enterprise WeChat")

# Segment types keyed by (R is high, F is high, M is high)
SEGMENT_MAP = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}
SEGMENT_TYPES = (
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
)

REQUIRED_COLUMNS = {
    "store": ["store_key", "store_id", "brand_name", "org_path", "private_domain_type",
              "opening_date", "a_value_type"],
    "sales": ["trans_date", "store_key", "amount", "biz_id"],
    "warehouse": ["biz_id", "git_repo"],
}

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
STATS_COLUMNS = ["segment_type", "store_count_proportion", "amount_contribution_proportion"]


# ----------------------------------------------------------------------------
# Numerical helpers for STL-style decomposition (LOESS-based, numpy only)
# ----------------------------------------------------------------------------

def _loess(x: np.ndarray, y: np.ndarray, frac: float) -> np.ndarray:
    """Local linear tricube-weighted smoothing evaluated at every x."""
    n = len(x)
    if n == 0:
        return np.empty(0)
    if n < 3:
        return np.full(n, float(np.mean(y)))
    k = min(n, max(3, int(math.ceil(frac * n))))
    out = np.empty(n)
    for i in range(n):
        dx = x - x[i]
        d = np.abs(dx)
        h = np.partition(d, k - 1)[k - 1]
        if h <= 0:
            out[i] = float(np.mean(y[d == 0]))
            continue
        u = d / h
        w = np.where(u < 1.0, (1.0 - u ** 3) ** 3, 0.0)
        sw = w.sum()
        if sw <= 0:
            out[i] = y[i]
            continue
        sx = (w * dx).sum()
        sxx = (w * dx * dx).sum()
        sy = (w * y).sum()
        sxy = (w * dx * y).sum()
        den = sw * sxx - sx * sx
        if abs(den) < 1e-12 * max(1.0, sw * sxx):
            out[i] = sy / sw
        else:
            out[i] = (sxx * sy - sx * sxy) / den
    return out


def _moving_average(y: np.ndarray, window: int) -> np.ndarray:
    return pd.Series(y).rolling(window, center=True, min_periods=1).mean().to_numpy()


def _stl_decompose(y: np.ndarray, period: int, inner_iter: int = 2):
    """Simplified STL: inner loop of cycle-subseries LOESS and LOESS trend."""
    n = len(y)
    t = np.arange(n, dtype=float)
    trend_frac = min(1.0, max(0.2, 1.5 * period / n))
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner_iter):
        detrended = y - trend
        cycle = np.zeros(n)
        for phase in range(period):
            idx = np.arange(phase, n, period)
            cycle[idx] = _loess(np.arange(len(idx), dtype=float), detrended[idx], 0.75)
        low = _moving_average(cycle, period)
        low = _moving_average(low, period)
        low = _moving_average(low, 3)
        seasonal = cycle - low
        trend = _loess(t, y - seasonal, trend_frac)
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _decompose_series(y: np.ndarray):
    """Decompose a monthly series into trend, seasonal and residual arrays."""
    n = len(y)
    t = np.arange(n, dtype=float)
    if n >= 24:
        return _stl_decompose(y, 12)
    trend = _loess(t, y, 0.75)
    seasonal = np.zeros(n)
    residual = y - trend
    return trend, seasonal, residual


# ----------------------------------------------------------------------------
# Data processor
# ----------------------------------------------------------------------------

class DataProcessor:
    """Integrates, cleanses and analyses store and sales data."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        # Configurable RFM tier thresholds (score 3 = high, 2 = medium, 1 = low)
        self.rfm_thresholds = {
            "recency": {"high": 30, "mid": 90},        # days since last transaction (lower is better)
            "frequency": {"high": 1.0, "mid": 0.5},    # average monthly transactions
            "monetary": {"high": 1000.0, "mid": 500.0},  # average monthly transaction amount
        }

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------

    def load_data(self, store_df, sales_df, warehouse_df):
        """Store copies of the three simulated source tables."""
        for name, df in (("store", store_df), ("sales", sales_df), ("warehouse", warehouse_df)):
            if df is None:
                raise ValueError(f"{name} table is None")
            missing = [c for c in REQUIRED_COLUMNS[name] if c not in df.columns]
            if missing:
                raise ValueError(f"{name} table is missing columns: {missing}")

        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.store_df["store_key"] = self.store_df["store_key"].astype(str)
        self.sales_df["store_key"] = self.sales_df["store_key"].astype(str)
        self.sales_df["biz_id"] = self.sales_df["biz_id"].astype(str)
        self.warehouse_df["biz_id"] = self.warehouse_df["biz_id"].astype(str)

    @staticmethod
    def _is_blank(value) -> bool:
        if value is None:
            return True
        try:
            if pd.isna(value):
                return True
        except (TypeError, ValueError):
            pass
        return str(value).strip() == ""

    def data_integration(self) -> pd.DataFrame:
        """Join, filter, cleanse and deduplicate the loaded tables."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

        # Store dimension: fill missing brand names, keep relevant high-value stores
        stores = self.store_df.copy()
        stores["brand_name"] = stores["brand_name"].apply(
            lambda v: DEFAULT_BRAND_NAME if self._is_blank(v) else str(v)
        )
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE_LABEL)
            & (stores["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES))
        ]
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: remove NULL amounts
        sales = self.sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna()]
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])

        # Warehouse information
        warehouses = self.warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")

        # Multi-table join: store_key and biz_id
        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged.merge(warehouses, on="biz_id", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening
        merged = merged[(merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])]

        # Deduplication on (biz_id, trans_date, store_id), keep latest by trans_date desc
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------

    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute recency (days), frequency and monetary per store."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        now = pd.Timestamp(datetime.now())

        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days.astype(float)
        months = (span_days / 30.0).clip(lower=1.0)
        recency = (now - grouped["last_date"]).dt.days.astype(int)

        return pd.DataFrame({
            "store_id": grouped["store_id"].values,
            "recency": recency.values,
            "frequency": (grouped["tx_count"] / months).astype(float).values,
            "monetary": (grouped["total_amount"] / months).astype(float).values,
        }, columns=RFM_COLUMNS)

    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """STL-style decomposition of each store's monthly transaction amount.

        The monthly series is the total amount per calendar month (missing months
        are zero). The store-level components are the most recent values of the
        trend, seasonal and residual series.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _decompose_series(series)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """Create value_tag per store from RFM metrics and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "recency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_part = decomp_df[["store_id", "trend"]]
            merged = base.merge(trend_part, on="store_id", how="left")
        else:
            merged = base.assign(trend=np.nan)
        trend = merged["trend"].fillna(merged["monetary"])

        monetary = merged["monetary"].astype(float)
        recency = merged["recency"].astype(float)
        growth = (trend >= monetary) & (monetary > 0)
        stable = recency <= 180

        tags = np.select(
            [growth.to_numpy(), stable.to_numpy()],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags},
                            columns=TAG_COLUMNS)

    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Assign R/F/M scores (1-3) and an 8-way segment type."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        th = self.rfm_thresholds
        rec = out["recency"].astype(float)
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        # Lower recency (days) is better, so scores are inverted
        out["R_score"] = np.where(rec <= th["recency"]["high"], 3,
                                  np.where(rec <= th["recency"]["mid"], 2, 1)).astype(int)
        out["F_score"] = np.where(freq >= th["frequency"]["high"], 3,
                                  np.where(freq >= th["frequency"]["mid"], 2, 1)).astype(int)
        out["M_score"] = np.where(mon >= th["monetary"]["high"], 3,
                                  np.where(mon >= th["monetary"]["mid"], 2, 1)).astype(int)

        out["segment"] = [
            SEGMENT_MAP[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ------------------------------------------------------------------
    # Pipeline
    # ------------------------------------------------------------------

    def process_all(self) -> pd.DataFrame:
        """Run the full pipeline; returns one row per transaction."""
        joined = self.data_integration()
        result_columns = list(joined.columns) + [
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link"
        ]
        if joined.empty:
            return pd.DataFrame(columns=result_columns)

        base = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)[["store_id", "segment"]]

        store_metrics = (
            rfm.merge(segments, on="store_id", how="left")
            .merge(tags, on="store_id", how="left")
        )

        result = joined.merge(
            store_metrics[["store_id", "recency", "frequency", "monetary", "segment", "value_tag"]],
            on="store_id",
            how="left",
        )
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/stores/" + result["store_id"].astype(str)
            + "/transactions/" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Segment statistics and filtering
    # ------------------------------------------------------------------

    @staticmethod
    def calculate_segment_statistics(df: pd.DataFrame) -> pd.DataFrame:
        """Store-count and amount-contribution proportions per segment type."""
        if df is None or df.empty:
            return pd.DataFrame(columns=STATS_COLUMNS)

        stores = df[["store_id", "segment"]].drop_duplicates(subset=["store_id"])
        store_counts = stores["segment"].value_counts()
        total_stores = max(len(stores), 1)

        amounts = df.groupby("segment")["amount"].sum()
        total_amount = float(df["amount"].sum())
        if total_amount == 0:
            total_amount = 1.0

        rows = []
        for seg in SEGMENT_TYPES:
            count = int(store_counts.get(seg, 0))
            amount = float(amounts.get(seg, 0.0))
            rows.append({
                "segment_type": seg,
                "store_count_proportion": count / total_stores,
                "amount_contribution_proportion": amount / total_amount,
            })
        return pd.DataFrame(rows, columns=STATS_COLUMNS)

    @staticmethod
    def filter_by_segment(df: pd.DataFrame, segment_type: str) -> pd.DataFrame:
        """Return only the rows belonging to the given segment type."""
        if df is None or df.empty:
            return df
        return df[df["segment"] == segment_type].reset_index(drop=True)
