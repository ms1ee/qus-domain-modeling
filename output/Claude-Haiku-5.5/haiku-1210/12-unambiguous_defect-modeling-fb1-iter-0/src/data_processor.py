"""Data cleansing, feature engineering, RFM segmentation and STL decomposition."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
UNKNOWN_BRAND = "Unknown Brand"
UNKNOWN_REPO = "UNKNOWN_REPO"
DEFAULT_RELEVANT_DOMAIN_TYPES: Tuple[str, ...] = (
    "Enterprise WeChat",
    "Mini Program",
    "Official Account",
)

# Key: 4*R_high + 2*F_high + M_high, where "high" means score 3.
SEGMENT_BY_CODE = {
    7: "High-Value Customer",
    3: "Important Retention Customer",
    5: "Important Development Customer",
    1: "Important Recovery Customer",
    6: "General Value Customer",
    2: "General Retained Customer",
    4: "General Development Customer",
    0: "General New Customer",
}
SEGMENT_TYPES: Tuple[str, ...] = tuple(SEGMENT_BY_CODE[c] for c in sorted(SEGMENT_BY_CODE, reverse=True))

TAG_GROWTH = "Growth High Value"
TAG_STABLE = "Stable High Value"
TAG_POTENTIAL = "Potential High Value"

SEASONAL_PERIOD = 12
MIN_MONTHS_FOR_SEASONAL = 2 * SEASONAL_PERIOD
SEASONAL_LOESS_WINDOW = 7

STORE_REQUIRED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_REQUIRED_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_REQUIRED_COLUMNS = ["biz_id", "git_repo"]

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
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
ANALYTIC_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
PROCESSED_COLUMNS = INTEGRATED_COLUMNS + ANALYTIC_COLUMNS


@dataclass
class RFMThresholds:
    """Configurable tier thresholds (industry-style defaults).

    Recency is in days since the last transaction (smaller is better).
    Frequency is average monthly transactions (larger is better).
    Monetary is average monthly transaction amount (larger is better).
    """

    recency_high_max_days: float = 30.0
    recency_mid_max_days: float = 90.0
    frequency_high_min: float = 3.0
    frequency_mid_min: float = 1.0
    monetary_high_min: float = 3000.0
    monetary_mid_min: float = 1000.0


def _moving_average(values: np.ndarray, window: int) -> np.ndarray:
    window = max(1, int(window))
    return pd.Series(values, dtype=float).rolling(window=window, center=True, min_periods=1).mean().to_numpy()


def _loess(values: np.ndarray, window: int) -> np.ndarray:
    """Local weighted linear regression smoother (tricube weights)."""
    y = np.asarray(values, dtype=float)
    n = y.size
    if n <= 2:
        return y.copy()
    k = min(n, max(3, int(window)))
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        d = np.abs(x - i)
        h = np.partition(d, k - 1)[k - 1]
        h = max(h, 1e-9)
        w = np.where(d < h, (1.0 - (d / h) ** 3) ** 3, 0.0)
        total = w.sum()
        if total <= 0:
            out[i] = y[i]
            continue
        mx = (w * x).sum() / total
        my = (w * y).sum() / total
        sxx = (w * (x - mx) ** 2).sum()
        sxy = (w * (x - mx) * (y - my)).sum()
        slope = sxy / sxx if sxx > 1e-12 else 0.0
        intercept = my - slope * mx
        out[i] = intercept + slope * i
    return out


def _trend_window(period: int) -> int:
    return int(math.ceil(1.5 * period / (1.0 - 1.5 / SEASONAL_LOESS_WINDOW)))


def _stl_decompose(values: Iterable[float], period: int = SEASONAL_PERIOD, inner_iterations: int = 2):
    """Simplified STL decomposition implemented with numpy/pandas only.

    Returns (trend, seasonal, residual) arrays of the same length as the input.
    Seasonality is only estimated when at least two full seasonal cycles exist.
    """
    y = np.asarray(list(values), dtype=float)
    n = y.size
    if n == 0:
        empty = np.zeros(0)
        return empty, empty.copy(), empty.copy()

    if period < 2 or n < 2 * period:
        trend = _loess(y, window=7)
        seasonal = np.zeros(n)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    t_window = _trend_window(period)
    for _ in range(inner_iterations):
        detrended = y - trend
        cycle = np.empty(n)
        for phase in range(period):
            idx = np.arange(phase, n, period)
            cycle[idx] = _loess(detrended[idx], window=SEASONAL_LOESS_WINDOW)
        low = _moving_average(cycle, period)
        low = _moving_average(low, period)
        low = _moving_average(low, 3)
        seasonal = cycle - low
        trend = _loess(y - seasonal, window=t_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs cleansing, integration, RFM analysis, STL decomposition and tagging."""

    def __init__(
        self,
        relevant_domain_types: Optional[Iterable[str]] = None,
        rfm_thresholds: Optional[RFMThresholds] = None,
        trend_threshold: float = 0.05,
        dormant_days: int = 180,
    ) -> None:
        self._relevant = (
            tuple(relevant_domain_types) if relevant_domain_types is not None else DEFAULT_RELEVANT_DOMAIN_TYPES
        )
        self._thresholds = rfm_thresholds if rfm_thresholds is not None else RFMThresholds()
        self._trend_threshold = float(trend_threshold)
        self._dormant_days = int(dormant_days)
        self._store_df: Optional[pd.DataFrame] = None
        self._sales_df: Optional[pd.DataFrame] = None
        self._warehouse_df: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df: pd.DataFrame, sales_df: pd.DataFrame, warehouse_df: pd.DataFrame) -> None:
        checks = (
            ("store_df", store_df, STORE_REQUIRED_COLUMNS),
            ("sales_df", sales_df, SALES_REQUIRED_COLUMNS),
            ("warehouse_df", warehouse_df, WAREHOUSE_REQUIRED_COLUMNS),
        )
        for name, df, required in checks:
            if not isinstance(df, pd.DataFrame):
                raise TypeError(f"{name} must be a pandas DataFrame")
            missing = [c for c in required if c not in df.columns]
            if missing:
                raise ValueError(f"{name} is missing columns: {missing}")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _ensure_loaded(self) -> None:
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration/cleanse
    def data_integration(self) -> pd.DataFrame:
        """Join, cleanse, filter and deduplicate the loaded tables.

        Returns the joined and filtered rows with all of their columns.
        """
        self._ensure_loaded()
        stores = self._store_df.copy()
        sales = self._sales_df.copy()
        warehouses = self._warehouse_df.copy()

        # Missing value handling for store dimension.
        brand = stores["brand_name"].astype("object")
        missing_brand = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.mask(missing_brand, UNKNOWN_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Conditional filtering: high-value stores with relevant private domain types.
        selected = stores[
            (stores["a_value_type"] == HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(list(self._relevant)))
        ]
        if selected.empty:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)

        # Sales cleansing: remove NULL amounts, non-positive amounts and invalid dates.
        sales = sales.drop(columns=["store_id"], errors="ignore")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["trans_date", "amount"])
        sales = sales[sales["amount"] > 0]

        # Multi-table join: store dimension <-> sales via store_key.
        joined = sales.merge(selected, on="store_key", how="inner")

        # Outlier filter: transactions before the store opening date are abnormal.
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Join sales <-> warehouse via biz_id.
        warehouses = warehouses.drop_duplicates(subset=["biz_id"], keep="first")
        joined = joined.merge(warehouses[["biz_id", "git_repo"]], on="biz_id", how="left")
        joined["git_repo"] = joined["git_repo"].fillna(UNKNOWN_REPO)

        # Deduplication on biz_id + trans_date + store_id, keeping the first row
        # after sorting by trans_date in descending order.
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        joined = joined.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute recency (days), frequency (monthly transactions) and monetary (monthly amount)."""
        for col in ("store_id", "trans_date", "amount"):
            if col not in df.columns:
                raise ValueError(f"calculate_rfm_metrics requires column '{col}'")
        work = df[["store_id", "trans_date", "amount"]].copy()
        work["trans_date"] = pd.to_datetime(work["trans_date"], errors="coerce")
        work["amount"] = pd.to_numeric(work["amount"], errors="coerce")
        work = work.dropna(subset=["trans_date", "amount"])
        if work.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        grouped = (
            work.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(int)
        span_months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        frequency = grouped["txn_count"].astype(float) / span_months
        monetary = grouped["total_amount"].astype(float) / span_months

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.values,
                "frequency": frequency.values,
                "monetary": monetary.values,
            },
            columns=RFM_COLUMNS,
        )

    # ------------------------------------------------------------- STL / trend
    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """Decompose each store's monthly transaction amount (sum per month) with STL.

        The monthly series is the total transaction amount per calendar month, so its
        level is on the same scale as the RFM monetary value (average monthly amount).

        Output per store:
          trend    - last value of the trend component
          seasonal - last value of the seasonal component
          residual - last value of the residual component
        """
        for col in ("store_id", "trans_date", "amount"):
            if col not in df.columns:
                raise ValueError(f"time_series_decomposition requires column '{col}'")
        work = df[["store_id", "trans_date", "amount"]].copy()
        work["trans_date"] = pd.to_datetime(work["trans_date"], errors="coerce")
        work["amount"] = pd.to_numeric(work["amount"], errors="coerce")
        work = work.dropna(subset=["trans_date", "amount"])
        if work.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        work["month"] = work["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = work.groupby(["store_id", "month"])["amount"].sum().reset_index()

        rows = []
        for store_id, sub in monthly.groupby("store_id"):
            series = pd.Series(sub["amount"].to_numpy(dtype=float), index=pd.DatetimeIndex(sub["month"]))
            series = series.sort_index()
            full_index = pd.date_range(series.index.min(), series.index.max(), freq="MS")
            series = series.reindex(full_index).interpolate(method="linear", limit_direction="both")
            values = series.to_numpy(dtype=float)
            period = SEASONAL_PERIOD if values.size >= MIN_MONTHS_FOR_SEASONAL else 0
            trend, seasonal, residual = _stl_decompose(values, period=period)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]) if trend.size else 0.0,
                    "seasonal": float(seasonal[-1]) if seasonal.size else 0.0,
                    "residual": float(residual[-1]) if residual.size else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """Combine RFM metrics with the STL trend to label each store's high-value attribute.

        The current trend level is compared with the store's average monthly amount
        (monetary). A trend clearly above the average indicates growth; clearly below
        indicates decline. Dormant stores (recency beyond the dormant threshold) are
        treated as potential high-value stores needing reactivation.
        """
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
        else:
            trend_df = pd.DataFrame(columns=["store_id", "trend"])
        merged = rfm_df[["store_id", "recency", "monetary"]].merge(trend_df, on="store_id", how="left")
        monetary = merged["monetary"].astype(float).to_numpy()
        trend_level = merged["trend"].astype(float).fillna(merged["monetary"].astype(float)).to_numpy()
        recency = merged["recency"].astype(float).fillna(0.0).to_numpy()

        ratio = trend_level / np.maximum(np.abs(monetary), 1e-9) - 1.0
        thr = self._trend_threshold
        conditions = [
            (ratio > thr) & (recency <= self._dormant_days),
            (ratio < -thr) | (recency > self._dormant_days),
        ]
        choices = [TAG_GROWTH, TAG_POTENTIAL]
        tags = np.select(conditions, choices, default=TAG_STABLE)
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags}, columns=TAG_COLUMNS)

    # ------------------------------------------------------------ segmentation
    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Assign 1-3 scores per RFM dimension and map to one of 8 segment types."""
        t = self._thresholds
        df = rfm_df.copy()
        recency = df["recency"].astype(float).to_numpy()
        frequency = df["frequency"].astype(float).to_numpy()
        monetary = df["monetary"].astype(float).to_numpy()

        r_score = np.where(recency <= t.recency_high_max_days, 3,
                           np.where(recency <= t.recency_mid_max_days, 2, 1)).astype(int)
        f_score = np.where(frequency >= t.frequency_high_min, 3,
                           np.where(frequency >= t.frequency_mid_min, 2, 1)).astype(int)
        m_score = np.where(monetary >= t.monetary_high_min, 3,
                           np.where(monetary >= t.monetary_mid_min, 2, 1)).astype(int)

        codes = (r_score == 3).astype(int) * 4 + (f_score == 3).astype(int) * 2 + (m_score == 3).astype(int)
        segments = [SEGMENT_BY_CODE[int(c)] for c in codes]

        df["R_score"] = r_score
        df["F_score"] = f_score
        df["M_score"] = m_score
        df["segment"] = segments
        return df.reset_index(drop=True)

    # ---------------------------------------------------------------- pipeline
    def process_all(self) -> pd.DataFrame:
        """Run the whole pipeline; returns one row per (deduplicated) transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)[["store_id", "segment"]]

        result = (
            integrated.merge(rfm, on="store_id", how="left")
            .merge(segments, on="store_id", how="left")
            .merge(tags, on="store_id", how="left")
        )
        date_str = pd.to_datetime(result["trans_date"]).dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/transactions/"
            + date_str
        )
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result = result.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")

        ordered: List[str] = list(integrated.columns) + [c for c in ANALYTIC_COLUMNS if c not in integrated.columns]
        return result[ordered].reset_index(drop=True)
