"""Data integration, cleansing, RFM metrics, STL-style decomposition and segmentation."""

from datetime import datetime
from typing import Optional, Tuple

import numpy as np
import pandas as pd

DEFAULT_BRAND = "Unknown Brand"
HIGH_VALUE_TYPE = "High Value"
RELEVANT_DOMAIN_TYPES = ["Mini Program", "Enterprise WeChat", "Official Account"]

# Configurable RFM thresholds. Each entry is either None (data-driven terciles)
# or a tuple (lo, hi) in natural units:
#   recency:   score 3 if value <= hi, score 2 if value <= lo, otherwise 1
#   frequency: score 3 if value >= hi, score 2 if value >= lo, otherwise 1
#   monetary:  score 3 if value >= hi, score 2 if value >= lo, otherwise 1
RFM_THRESHOLDS = {"recency": None, "frequency": None, "monetary": None}

# Trend-to-monetary ratio boundaries used for value tags.
GROWTH_RATIO = 1.05
POTENTIAL_RATIO = 0.95

SEGMENT_MAP = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
OUTPUT_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "R_score",
    "F_score",
    "M_score",
    "segment",
    "value_tag",
    "detail_link",
]


def _loess(y: np.ndarray, window: int) -> np.ndarray:
    """Local linear tricube-weighted smoother evaluated at every index."""
    n = len(y)
    out = np.empty(n, dtype=float)
    x = np.arange(n, dtype=float)
    k = min(window, n)
    for i in range(n):
        d = np.abs(x - i)
        idx = np.argsort(d, kind="stable")[:k]
        dmax = d[idx].max()
        if dmax == 0:
            out[i] = y[i]
            continue
        u = d[idx] / (dmax + 1e-9)
        w = (1.0 - u ** 3) ** 3
        if w.sum() <= 0:
            out[i] = y[idx].mean()
            continue
        X = np.column_stack([np.ones(len(idx)), x[idx] - i])
        sw = np.sqrt(w)
        beta = np.linalg.lstsq(X * sw[:, None], y[idx] * sw, rcond=None)[0]
        out[i] = beta[0]
    return out


def _odd_window(w: int, n: int) -> int:
    w = min(w, n)
    if w % 2 == 0:
        w -= 1
    return max(w, 3)


def _stl_decompose(y: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """STL-style additive decomposition (LOESS trend + cycle-subseries seasonal).

    Implemented with numpy only (no statsmodels), following the STL inner loop
    in simplified form.
    """
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty, empty
    if n < 3:
        trend = np.full(n, float(y.mean()))
        seasonal = np.zeros(n)
        return trend, seasonal, y - trend - seasonal

    period = 12 if n >= 24 else (n // 2 if n >= 4 else 1)
    if period >= 2:
        window = _odd_window(2 * period + 1, n)
    else:
        window = _odd_window(max(3, n // 2), n)

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(2):
        if period >= 2:
            detrended = y - trend
            phase_means = np.array([detrended[p::period].mean() for p in range(period)])
            phase_means = phase_means - phase_means.mean()
            seasonal = phase_means[np.arange(n) % period]
        deseasonalized = y - seasonal
        trend = _loess(deseasonalized, window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _rfm_cutoffs(values: pd.Series, configured, higher_is_better: bool) -> Tuple[float, float]:
    if configured is not None:
        return float(configured[0]), float(configured[1])
    q1 = float(values.quantile(1 / 3))
    q2 = float(values.quantile(2 / 3))
    if higher_is_better:
        return q1, q2
    return q2, q1


def _rfm_score(values: pd.Series, lo: float, hi: float, higher_is_better: bool) -> np.ndarray:
    v = values.to_numpy(dtype=float)
    if higher_is_better:
        return np.where(v >= hi, 3, np.where(v >= lo, 2, 1)).astype(int)
    return np.where(v <= hi, 3, np.where(v <= lo, 2, 1)).astype(int)


class DataProcessor:
    """Runs the integration, cleansing, feature engineering and segmentation pipeline."""

    def __init__(self) -> None:
        self.store_df: Optional[pd.DataFrame] = None
        self.sales_df: Optional[pd.DataFrame] = None
        self.warehouse_df: Optional[pd.DataFrame] = None

    def load_data(self, store_df, sales_df, warehouse_df) -> None:
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self) -> None:
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self) -> pd.DataFrame:
        """Join the loaded tables and keep only relevant high-value stores.

        Join logic:
          - store dimension  <-> sales detail   via store_key
          - sales detail     <-> warehouse info via biz_id
        """
        self._check_loaded()

        # Store dimension: fill missing brand names, keep relevant high-value stores.
        stores = self.store_df.copy()
        brand = stores["brand_name"]
        empty_brand = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.where(~empty_brand, DEFAULT_BRAND)
        mask = (stores["a_value_type"] == HIGH_VALUE_TYPE) & (
            stores["private_domain_type"].isin(RELEVANT_DOMAIN_TYPES)
        )
        stores = stores[mask].copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Sales detail: normalise types; store_id is taken from the store dimension.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        if "store_id" in sales.columns:
            sales = sales.drop(columns=["store_id"])

        # Join store dimension via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")

        # Join warehouse information via biz_id.
        wh = self.warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")
        merged = merged.merge(wh, on="biz_id", how="inner")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        return merged

    def _cleanse(self, df: pd.DataFrame) -> pd.DataFrame:
        """Missing-value removal, outlier filtering and composite-key deduplication."""
        if len(df) == 0:
            return df.copy()

        # Missing values: remove NULL amounts (and unusable dates).
        cleaned = df.dropna(subset=["amount", "trans_date"])

        # Outliers: non-positive amounts and transactions before store opening.
        cleaned = cleaned[
            (cleaned["amount"] > 0) & (cleaned["trans_date"] >= cleaned["opening_date"])
        ]

        # Deduplicate on the composite key, keeping the latest trans_date record.
        cleaned = cleaned.sort_values(
            "trans_date", ascending=False, kind="mergesort"
        ).drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        cleaned = cleaned.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        return cleaned

    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """One row per store: store_id, recency (days), frequency and monetary (monthly averages)."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if len(d) == 0:
            return pd.DataFrame(columns=RFM_COLUMNS)

        g = d.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((g["last_date"] - g["first_date"]).dt.days / 30).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        recency = (now - g["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "store_id": g["store_id"],
                "recency": recency.astype(float),
                "frequency": (g["tx_count"] / months).astype(float),
                "monetary": (g["total_amount"] / months).astype(float),
            }
        )
        return result.reset_index(drop=True)

    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """STL-style decomposition of each store's monthly transaction amount.

        Returns one row per store with the latest trend, seasonal and residual values.
        """
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, grp in d.groupby("store_id", sort=True):
            monthly = grp.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(y)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """One row per store with value_tag from trend-to-monetary ratio."""
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        safe_monetary = merged["monetary"].where(merged["monetary"] > 0)
        ratio = (merged["trend"] / safe_monetary).to_numpy(dtype=float)
        tags = np.select(
            [ratio >= GROWTH_RATIO, ratio < POTENTIAL_RATIO],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Adds R_score, F_score, M_score (1-3) and the 8-way segment label."""
        out = rfm_df.copy()
        if len(out) == 0:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        r_lo, r_hi = _rfm_cutoffs(out["recency"], RFM_THRESHOLDS["recency"], higher_is_better=False)
        f_lo, f_hi = _rfm_cutoffs(out["frequency"], RFM_THRESHOLDS["frequency"], higher_is_better=True)
        m_lo, m_hi = _rfm_cutoffs(out["monetary"], RFM_THRESHOLDS["monetary"], higher_is_better=True)

        out["R_score"] = _rfm_score(out["recency"], r_lo, r_hi, higher_is_better=False)
        out["F_score"] = _rfm_score(out["frequency"], f_lo, f_hi, higher_is_better=True)
        out["M_score"] = _rfm_score(out["monetary"], m_lo, m_hi, higher_is_better=True)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (int(r) == 3, int(f) == 3, int(m) == 3)
            segments.append(SEGMENT_MAP[key])
        out["segment"] = segments
        return out.reset_index(drop=True)

    def process_all(self) -> pd.DataFrame:
        """Run the full pipeline; one output row per transaction."""
        joined = self._cleanse(self.data_integration())
        if len(joined) == 0:
            return pd.DataFrame(columns=list(joined.columns) + OUTPUT_EXTRA_COLUMNS)

        base = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm).merge(tags, on="store_id", how="left")

        result = joined.merge(
            seg[
                [
                    "store_id",
                    "recency",
                    "frequency",
                    "monetary",
                    "R_score",
                    "F_score",
                    "M_score",
                    "segment",
                    "value_tag",
                ]
            ],
            on="store_id",
            how="left",
        )
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + date_str
        )
        return result.reset_index(drop=True)
