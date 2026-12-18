"""Data integration, cleansing, feature engineering, RFM segmentation and
time-series decomposition for high-value store analytics."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
UNKNOWN_BRAND = "Unknown Brand"
RELEVANT_PRIVATE_DOMAIN_TYPES: List[str] = [
    "Enterprise WeChat",
    "Membership Mini Program",
    "Brand App",
]

# Configurable RFM tier thresholds.
# Recency is in days (smaller is better); frequency is average monthly
# transactions; monetary is average monthly transaction amount.
DEFAULT_RFM_THRESHOLDS: Dict[str, float] = {
    "recency_high": 30,
    "recency_mid": 90,
    "frequency_high": 4.0,
    "frequency_mid": 2.0,
    "monetary_high": 5000.0,
    "monetary_mid": 2000.0,
}

GROWTH_RATIO = 1.05
POTENTIAL_RATIO = 0.95
DAYS_PER_MONTH = 30.0

# Key: (R is high, F is high, M is high) -> segment name
SEGMENT_BY_CODE: Dict[tuple, str] = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General New Customer",
    (0, 0, 0): "General Development Customer",
}

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_COLUMNS = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
RESULT_COLUMNS = [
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
    "segment",
    "value_tag",
    "detail_link",
]
STAT_COLUMNS = [
    "segment",
    "store_count",
    "store_count_proportion",
    "total_amount",
    "amount_contribution_proportion",
]


def _fill_brand(value) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return UNKNOWN_BRAND


def _normalize_label(value) -> str:
    """Case-insensitive, whitespace-tolerant label for comparisons."""
    return " ".join(str(value).split()).lower()


def _stl_last_components(series: np.ndarray):
    """Simplified STL decomposition (loess-like rolling trend + periodic seasonal).

    Returns the last trend, seasonal and residual values of the series.
    """
    y = np.asarray(series, dtype=float)
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 4:
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
    else:
        period = min(12, max(2, n // 2)) if n < 24 else 12
        window = period if period % 2 == 1 else period + 1
        seasonal = np.zeros(n)
        trend = np.zeros(n)
        for _ in range(2):
            deseasoned = y - seasonal
            trend = (
                pd.Series(deseasoned)
                .rolling(window=window, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
            detrended = y - trend
            cycle = np.array([detrended[i::period].mean() for i in range(period)])
            cycle = cycle - cycle.mean()
            seasonal = np.array([cycle[i % period] for i in range(n)])
    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


def compute_segment_statistics(df: pd.DataFrame) -> pd.DataFrame:
    """Store-count and amount-contribution proportions per segment type.

    `df` is a processed transaction-level DataFrame (needs store_id, amount, segment).
    """
    if df is None or df.empty or "segment" not in df.columns:
        return pd.DataFrame(columns=STAT_COLUMNS)
    total_stores = df["store_id"].nunique()
    total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())
    rows = []
    for segment, group in df.groupby("segment"):
        store_count = int(group["store_id"].nunique())
        seg_amount = float(pd.to_numeric(group["amount"], errors="coerce").sum())
        rows.append(
            {
                "segment": segment,
                "store_count": store_count,
                "store_count_proportion": store_count / total_stores if total_stores else 0.0,
                "total_amount": seg_amount,
                "amount_contribution_proportion": seg_amount / total_amount if total_amount else 0.0,
            }
        )
    out = pd.DataFrame(rows, columns=STAT_COLUMNS)
    return out.sort_values("store_count", ascending=False).reset_index(drop=True)


class DataProcessor:
    """Runs integration, cleansing, RFM metrics, STL decomposition, value tags,
    segmentation and assembles the final per-transaction result."""

    def __init__(self, rfm_thresholds: Optional[Dict[str, float]] = None) -> None:
        self._thresholds: Dict[str, float] = dict(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self._thresholds.update(rfm_thresholds)
        self._store_df: Optional[pd.DataFrame] = None
        self._sales_df: Optional[pd.DataFrame] = None
        self._warehouse_df: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------ loading
    def load_data(self, store_df: pd.DataFrame, sales_df: pd.DataFrame, warehouse_df: pd.DataFrame) -> None:
        self._store_df = store_df.copy() if store_df is not None else pd.DataFrame(columns=STORE_COLUMNS)
        self._sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame(columns=SALES_COLUMNS)
        self._warehouse_df = (
            warehouse_df.copy() if warehouse_df is not None else pd.DataFrame(columns=WAREHOUSE_COLUMNS)
        )

    def _require_loaded(self) -> None:
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- cleansing/join
    def _prepare_stores(self) -> pd.DataFrame:
        s = self._store_df.copy()
        for col in STORE_COLUMNS:
            if col not in s.columns:
                s[col] = np.nan
        s["store_key"] = s["store_key"].astype(str).str.strip()
        s["store_id"] = s["store_id"].astype(str).str.strip()
        s["brand_name"] = s["brand_name"].apply(_fill_brand)
        s["opening_date"] = pd.to_datetime(s["opening_date"], errors="coerce")
        high_value = s["a_value_type"].apply(lambda v: _normalize_label(v) == _normalize_label(HIGH_VALUE_TYPE))
        s = s[high_value]
        relevant = {_normalize_label(t) for t in RELEVANT_PRIVATE_DOMAIN_TYPES}
        s = s[s["private_domain_type"].apply(lambda v: _normalize_label(v) in relevant)]
        s = s.drop_duplicates(subset=["store_key"], keep="first")
        return s[STORE_COLUMNS].copy()

    def _prepare_sales(self) -> pd.DataFrame:
        s = self._sales_df.copy()
        for col in SALES_COLUMNS:
            if col not in s.columns:
                s[col] = np.nan
        s["trans_date"] = pd.to_datetime(s["trans_date"], errors="coerce")
        s["amount"] = pd.to_numeric(s["amount"], errors="coerce")
        s["store_key"] = s["store_key"].astype(str).str.strip()
        s["biz_id"] = s["biz_id"].astype(str).str.strip()
        s = s.dropna(subset=["amount", "trans_date"])  # missing values
        s = s[s["amount"] > 0]  # outliers: non-positive amount
        return s[SALES_COLUMNS].reset_index(drop=True)

    def _prepare_warehouses(self) -> pd.DataFrame:
        w = self._warehouse_df.copy()
        for col in WAREHOUSE_COLUMNS:
            if col not in w.columns:
                w[col] = np.nan
        w["biz_id"] = w["biz_id"].astype(str).str.strip()
        w = w.drop_duplicates(subset=["biz_id"], keep="first")
        return w[WAREHOUSE_COLUMNS].copy()

    def data_integration(self) -> pd.DataFrame:
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._require_loaded()
        stores = self._prepare_stores()
        sales = self._prepare_sales()
        warehouses = self._prepare_warehouses()

        joined = sales.merge(stores, on="store_key", how="inner")
        joined = joined.merge(warehouses, on="biz_id", how="inner")
        # Outliers: transactions earlier than the store opening date.
        joined = joined[joined["trans_date"] >= joined["opening_date"]]
        # Deduplication on composite key, keeping the latest record.
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------- features
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """Per-store recency (days), frequency (avg monthly transactions),
        monetary (avg monthly transaction amount)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        g = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "count"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((g["last_date"] - g["first_date"]).dt.days / DAYS_PER_MONTH).clip(lower=1.0)
        now = pd.Timestamp(datetime.now().date())
        recency = (now - g["last_date"].dt.normalize()).dt.days.clip(lower=0).astype(int)

        out = pd.DataFrame(
            {
                "store_id": g["store_id"].values,
                "recency": recency.values,
                "frequency": (g["txn_count"] / months).astype(float).values,
                "monetary": (g["total_amount"] / months).astype(float).values,
            },
            columns=RFM_COLUMNS,
        )
        return out.reset_index(drop=True)

    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """STL-style decomposition of each store's monthly transaction amount.
        Returns the latest trend, seasonal and residual component per store."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])
        d["month"] = d["trans_date"].dt.to_period("M")

        rows = []
        for store_id, group in d.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum().sort_index()
            idx = pd.period_range(start=monthly.index.min(), end=monthly.index.max(), freq="M")
            series = monthly.reindex(idx, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _stl_last_components(series)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """value_tag from the trend-to-monetary ratio:
        Growth (>= 1.05), Potential (< 0.95), Stable otherwise."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)
        base = rfm_df[["store_id", "monetary"]].copy()
        base["monetary"] = pd.to_numeric(base["monetary"], errors="coerce")
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan
        base["trend"] = pd.to_numeric(base["trend"], errors="coerce")

        valid = base["monetary"].notna() & (base["monetary"] > 0) & base["trend"].notna()
        denom = base["monetary"].where(valid, np.nan)
        ratio = (base["trend"] / denom).to_numpy(dtype=float)
        tags = np.select(
            [ratio >= GROWTH_RATIO, ratio < POTENTIAL_RATIO],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags}, columns=TAG_COLUMNS)

    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Score R/F/M into tiers 1-3 (3 = best) and assign one of 8 segments."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=SEGMENT_COLUMNS)
        t = self._thresholds
        out = rfm_df.copy()
        r = pd.to_numeric(out["recency"], errors="coerce").fillna(np.inf)
        f = pd.to_numeric(out["frequency"], errors="coerce").fillna(-np.inf)
        m = pd.to_numeric(out["monetary"], errors="coerce").fillna(-np.inf)

        out["R_score"] = np.where(r <= t["recency_high"], 3, np.where(r <= t["recency_mid"], 2, 1)).astype(int)
        out["F_score"] = np.where(f >= t["frequency_high"], 3, np.where(f >= t["frequency_mid"], 2, 1)).astype(int)
        out["M_score"] = np.where(m >= t["monetary_high"], 3, np.where(m >= t["monetary_mid"], 2, 1)).astype(int)
        out["segment"] = [
            SEGMENT_BY_CODE[(int(rs == 3), int(fs == 3), int(ms == 3))]
            for rs, fs, ms in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out.reset_index(drop=True)

    # --------------------------------------------------------------- pipeline
    def process_all(self) -> pd.DataFrame:
        """Whole pipeline; one row per transaction."""
        data = self.data_integration()
        if data.empty:
            return pd.DataFrame(columns=RESULT_COLUMNS)

        metric_input = data[["store_id", "trans_date", "amount"]]
        rfm_df = self.calculate_rfm_metrics(metric_input)
        decomp_df = self.time_series_decomposition(metric_input)
        tags_df = self.generate_value_tags(rfm_df, decomp_df)
        seg_df = self.rfm_segmentation(rfm_df)

        result = data.merge(rfm_df, on="store_id", how="left")
        result = result.merge(seg_df[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags_df[["store_id", "value_tag"]], on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        # Repository URI referring to warehouse (git_repo), store (store_key) and transaction date.
        result["detail_link"] = [
            f"git://{repo}/{sk}/{ds}"
            for repo, sk, ds in zip(result["git_repo"], result["store_key"], date_str)
        ]
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return result[RESULT_COLUMNS]
