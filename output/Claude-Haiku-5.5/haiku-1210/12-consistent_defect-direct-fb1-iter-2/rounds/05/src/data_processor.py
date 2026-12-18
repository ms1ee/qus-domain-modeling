"""Data integration, cleansing, feature engineering and analytics.

Pipeline:
  1. load_data()                 - store / sales / warehouse tables
  2. data_integration()          - filtering, cleansing, deduplication, joins
  3. calculate_rfm_metrics()     - recency / frequency / monetary per store
  4. rfm_segmentation()          - R/F/M tiers and 8 customer segments
  5. time_series_decomposition() - STL decomposition of monthly amounts
  6. generate_value_tags()       - high-value attribute labels
  7. process_all()               - whole pipeline, one row per transaction
"""

from __future__ import annotations

import copy
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


HIGH_VALUE_TYPES = ("High", "High Value")
PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
DAYS_PER_MONTH = 30
DAYS_PER_WEEK = 7
STL_PERIOD = 12

# Configurable industry thresholds.
# recency_weeks: lower is better (score 3 when <= high, 2 when <= medium).
# frequency / monetary: higher is better (score 3 when >= high, 2 when >= medium).
DEFAULT_RFM_THRESHOLDS: Dict[str, Dict[str, float]] = {
    "recency_weeks": {"high": 4.0, "medium": 12.0},
    "frequency": {"high": 0.5, "medium": 0.2},
    "monetary": {"high": 1000.0, "medium": 400.0},
}

# Value-tag ratio thresholds: trend level / average monthly amount.
DEFAULT_VALUE_TAG_THRESHOLDS: Dict[str, float] = {"growth": 1.1, "stable": 0.9}

# (R high, F high, M high) -> segment name
SEGMENT_NAMES: Dict[Tuple[bool, bool, bool], str] = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}


def _fill_brand(value):
    if pd.isna(value) or str(value).strip() == "":
        return DEFAULT_BRAND
    return value


def _tier_scores(values: pd.Series, cfg: Dict[str, float], lower_is_better: bool) -> np.ndarray:
    """Return integer tier scores 1-3 (3 = best tier)."""
    v = pd.to_numeric(values, errors="coerce").to_numpy(dtype=float)
    high = cfg["high"]
    medium = cfg["medium"]
    if lower_is_better:
        is_high = v <= high
        is_med = v <= medium
    else:
        is_high = v >= high
        is_med = v >= medium
    return np.where(is_high, 3, np.where(is_med, 2, 1)).astype(int)


def _loess_1d(y: np.ndarray, window: int) -> np.ndarray:
    """Local linear LOESS smoother with tricube weights (x = 0..n-1)."""
    y = np.asarray(y, dtype=float)
    n = y.size
    if n == 0:
        return y.copy()
    if n < 3:
        return np.full(n, float(y.mean()))
    w_size = int(max(3, min(window, n)))
    x = np.arange(n, dtype=float)
    fitted = np.empty(n, dtype=float)
    for i in range(n):
        dist = np.abs(x - i)
        h = np.sort(dist)[w_size - 1]
        if h <= 0:
            h = 1.0
        u = dist / h
        w = np.where(u < 1.0, (1.0 - u ** 3) ** 3, 0.0)
        sw = w.sum()
        mx = (w * x).sum() / sw
        my = (w * y).sum() / sw
        vx = (w * (x - mx) ** 2).sum()
        if vx < 1e-12:
            fitted[i] = my
        else:
            b = (w * (x - mx) * (y - my)).sum() / vx
            fitted[i] = my + b * (i - mx)
    return fitted


def _moving_average(y: np.ndarray, k: int) -> np.ndarray:
    if k <= 1:
        return np.asarray(y, dtype=float).copy()
    pad_left = k // 2
    pad_right = k - 1 - pad_left
    padded = np.pad(np.asarray(y, dtype=float), (pad_left, pad_right), mode="edge")
    return np.convolve(padded, np.ones(k) / k, mode="valid")


def _stl_decompose(y: np.ndarray, period: int = STL_PERIOD, inner: int = 2):
    """Simplified STL (Seasonal-Trend decomposition using LOESS).

    Returns (trend, seasonal, residual) arrays of the same length as y.
    """
    y = np.asarray(y, dtype=float)
    n = y.size
    if n < 2 * period:
        trend = _loess_1d(y, window=max(3, n))
        seasonal = np.zeros(n, dtype=float)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    trend = np.zeros(n, dtype=float)
    seasonal = np.zeros(n, dtype=float)
    trend_window = min(n, 19)
    for _ in range(inner):
        detrended = y - trend
        cycle = np.zeros(n, dtype=float)
        for p in range(period):
            idx = np.arange(p, n, period)
            cycle[idx] = _loess_1d(detrended[idx], window=7)
        low = _moving_average(cycle, period)
        low = _moving_average(low, 3)
        seasonal = cycle - low
        trend = _loess_1d(y - seasonal, window=trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Loads simulated tables and produces the analytics dataset."""

    def __init__(
        self,
        rfm_thresholds: Optional[Dict[str, Dict[str, float]]] = None,
        value_tag_thresholds: Optional[Dict[str, float]] = None,
    ):
        self.rfm_thresholds = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            for key, cfg in rfm_thresholds.items():
                self.rfm_thresholds.setdefault(key, {}).update(cfg)
        self.value_tag_thresholds = dict(DEFAULT_VALUE_TAG_THRESHOLDS)
        if value_tag_thresholds:
            self.value_tag_thresholds.update(value_tag_thresholds)

        self._store_df: Optional[pd.DataFrame] = None
        self._sales_df: Optional[pd.DataFrame] = None
        self._warehouse_df: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------ #
    # loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df: pd.DataFrame, sales_df: pd.DataFrame, warehouse_df: pd.DataFrame):
        if store_df is None or sales_df is None or warehouse_df is None:
            raise ValueError("store_df, sales_df and warehouse_df must all be provided")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # integration and cleansing
    # ------------------------------------------------------------------ #
    def data_integration(self) -> pd.DataFrame:
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: fill brand names, keep high-value stores only.
        store = self._store_df.copy()
        store = store.drop_duplicates(subset=["store_key"], keep="first")
        if "brand_name" in store.columns:
            store["brand_name"] = store["brand_name"].apply(_fill_brand)
        if "opening_date" in store.columns:
            store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[
            store["a_value_type"].isin(HIGH_VALUE_TYPES)
            & store["private_domain_type"].isin(PRIVATE_DOMAIN_TYPES)
        ]

        # Sales detail: remove NULL amounts and non-positive amounts.
        sales = self._sales_df.copy()
        sales = sales.drop(columns=["store_id"], errors="ignore")  # store_id comes from store table
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key", "biz_id"])
        sales = sales[sales["amount"] > 0]

        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")

        # Multi-table joins: store <-> sales via store_key, sales <-> warehouse via biz_id.
        joined = sales.merge(store, on="store_key", how="inner")
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        # Outliers: transactions earlier than the store opening date.
        if "opening_date" in joined.columns:
            joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Deduplication on biz_id + trans_date + store_id, keeping the latest record.
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        joined = joined.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return joined

    # ------------------------------------------------------------------ #
    # helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _prepare_sales(df: pd.DataFrame) -> pd.DataFrame:
        out = df[["store_id", "trans_date", "amount"]].copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"], errors="coerce")
        out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
        out = out.dropna(subset=["store_id", "trans_date", "amount"])
        return out

    # ------------------------------------------------------------------ #
    # RFM
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """One row per store: store_id, recency (days), frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

        # Recency is counted in whole calendar days up to the current date.
        today = pd.Timestamp(datetime.now()).normalize()
        grouped = data.groupby("store_id")
        last = grouped["trans_date"].max()
        first = grouped["trans_date"].min()
        count = grouped.size().astype(float)
        total = grouped["amount"].sum()

        months = ((last - first).dt.days / DAYS_PER_MONTH).clip(lower=1.0)
        recency = (today - last.dt.normalize()).dt.days.astype(int)

        result = pd.DataFrame(
            {
                "recency": recency,
                "frequency": count / months,
                "monetary": total / months,
            }
        )
        result = result.rename_axis("store_id").reset_index()
        return result[columns]

    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Add R_score, F_score, M_score (1-3) and the 8-way segment label."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        weeks = pd.to_numeric(out["recency"], errors="coerce") / DAYS_PER_WEEK
        out["R_score"] = _tier_scores(weeks, self.rfm_thresholds["recency_weeks"], lower_is_better=True)
        out["F_score"] = _tier_scores(out["frequency"], self.rfm_thresholds["frequency"], lower_is_better=False)
        out["M_score"] = _tier_scores(out["monetary"], self.rfm_thresholds["monetary"], lower_is_better=False)

        r_high = (out["R_score"] == 3).tolist()
        f_high = (out["F_score"] == 3).tolist()
        m_high = (out["M_score"] == 3).tolist()
        out["segment"] = [
            SEGMENT_NAMES[(bool(r), bool(f), bool(m))] for r, f, m in zip(r_high, f_high, m_high)
        ]
        return out

    # ------------------------------------------------------------------ #
    # time series
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """STL decomposition of each store's monthly transaction amount.

        Returns one row per store with the latest trend, seasonal and residual values.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = self._prepare_sales(df)
        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = grp.groupby(grp["trans_date"].dt.to_period("M"))["amount"].sum()
            full_range = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_range, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(series, period=STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------ #
    # value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """One row per store with value_tag derived from RFM monetary and STL trend."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend = decomp_df[["store_id", "trend"]]
            merged = base.merge(trend, on="store_id", how="left")
        else:
            merged = base.assign(trend=np.nan)

        monetary = pd.to_numeric(merged["monetary"], errors="coerce").to_numpy(dtype=float)
        trend_v = pd.to_numeric(merged["trend"], errors="coerce").to_numpy(dtype=float)
        safe_monetary = np.where(monetary > 0, monetary, np.nan)
        ratio = trend_v / safe_monetary
        ratio = np.where(np.isfinite(ratio), ratio, 1.0)

        growth = self.value_tag_thresholds["growth"]
        stable = self.value_tag_thresholds["stable"]
        tags = np.select(
            [ratio >= growth, ratio >= stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------ #
    # full pipeline
    # ------------------------------------------------------------------ #
    def process_all(self) -> pd.DataFrame:
        """Run the whole pipeline; one row per transaction."""
        integrated = self.data_integration()
        result_columns = list(integrated.columns) + [
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
        ]
        if integrated.empty:
            return pd.DataFrame(columns=result_columns)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        seg = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(seg, decomp)

        result = integrated.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], date_str)
        ]
        return result.reset_index(drop=True)
