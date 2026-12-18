"""Data extraction/integration, cleansing, feature engineering, RFM segmentation
and the end-to-end processing pipeline.

Note: STL is implemented here as a classical additive decomposition
(centered moving-average trend, month-of-year seasonal means, residual),
because only pandas and numpy are available as third-party packages.
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_WAREHOUSE = "Unknown Warehouse"
DETAIL_BASE_URL = "https://retail-analytics.local/store-detail"
SEASONAL_PERIOD = 12
TREND_RATIO_THRESHOLD = 0.02  # relative monthly trend beyond which a store is growing/declining

# (high-tier cut, medium-tier cut). None values fall back to data-driven tertiles.
DEFAULT_RFM_THRESHOLDS: Dict[str, Tuple[Optional[float], Optional[float]]] = {
    "recency": (30.0, 90.0),     # days since last transaction, lower is better
    "frequency": (None, None),   # average monthly transactions, higher is better
    "monetary": (None, None),    # average monthly transaction amount, higher is better
}

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_COLUMNS = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
STATS_COLUMNS = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "biz_id",
    "trans_date",
    "amount",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]

# Keys are (R high, F high, M high) where "high" means score 3.
SEGMENT_MAP: Dict[Tuple[bool, bool, bool], str] = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}


def _score(values: np.ndarray, high_cut: float, medium_cut: float, lower_is_better: bool) -> np.ndarray:
    """Map values to tiers 3 (best), 2 (medium), 1 (low)."""
    if lower_is_better:
        return np.where(values <= high_cut, 3, np.where(values <= medium_cut, 2, 1)).astype(int)
    return np.where(values >= high_cut, 3, np.where(values >= medium_cut, 2, 1)).astype(int)


def _decompose_monthly(monthly: pd.Series) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Additive decomposition of a monthly series into trend, seasonal and residual."""
    y = monthly.to_numpy(dtype=float)
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty, empty

    if n >= 2 * SEASONAL_PERIOD:
        # Centered 2 x 12 moving average for the trend.
        ma = pd.Series(y).rolling(SEASONAL_PERIOD, center=True, min_periods=1).mean()
        trend = ma.rolling(2, center=True, min_periods=1).mean().to_numpy()
        detrended = pd.Series(y - trend)
        month_idx = np.asarray(monthly.index.month)
        month_means = detrended.groupby(month_idx).mean()
        month_means = month_means - month_means.mean()
        seasonal = np.array([month_means.get(m, 0.0) for m in month_idx], dtype=float)
    else:
        window = max(1, min(3, n))
        trend = pd.Series(y).rolling(window, center=True, min_periods=1).mean().to_numpy()
        seasonal = np.zeros(n)

    residual = y - trend - seasonal
    return trend, seasonal, residual


def compute_segment_statistics(df: pd.DataFrame) -> pd.DataFrame:
    """Store-count and amount-contribution proportions per RFM segment."""
    if df is None or df.empty:
        return pd.DataFrame(columns=STATS_COLUMNS)

    stores = df[["store_id", "segment"]].drop_duplicates(subset=["store_id"])
    store_count = stores.groupby("segment")["store_id"].size()
    amount_total = df.groupby("segment")["amount"].sum()

    stats = pd.DataFrame({"store_count": store_count, "amount_total": amount_total}).fillna(0)
    total_stores = float(stats["store_count"].sum())
    total_amount = float(stats["amount_total"].sum())

    stats["store_ratio"] = (stats["store_count"] / total_stores) if total_stores > 0 else 0.0
    stats["amount_ratio"] = (stats["amount_total"] / total_amount) if total_amount > 0 else 0.0
    stats["store_ratio"] = stats["store_ratio"].round(4)
    stats["amount_ratio"] = stats["amount_ratio"].round(4)
    stats["amount_total"] = stats["amount_total"].round(2)

    stats = stats.reset_index()[STATS_COLUMNS]
    return stats.sort_values("amount_ratio", ascending=False).reset_index(drop=True)


class DataProcessor:
    """Runs integration, cleansing, feature engineering and segmentation."""

    def __init__(
        self,
        thresholds: Optional[Dict[str, Tuple[Optional[float], Optional[float]]]] = None,
    ) -> None:
        self.thresholds: Dict[str, Tuple[Optional[float], Optional[float]]] = dict(DEFAULT_RFM_THRESHOLDS)
        if thresholds:
            self.thresholds.update(thresholds)
        self._store_df: Optional[pd.DataFrame] = None
        self._sales_df: Optional[pd.DataFrame] = None
        self._warehouse_df: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df: pd.DataFrame, sales_df: pd.DataFrame, warehouse_df: pd.DataFrame) -> None:
        checks = [
            ("store_df", store_df, ["store_key", "store_id", "a_value_type"]),
            ("sales_df", sales_df, ["trans_date", "store_key", "amount", "biz_id"]),
            ("warehouse_df", warehouse_df, ["biz_id", "git_repo"]),
        ]
        for name, frame, required in checks:
            if frame is None:
                raise ValueError(f"{name} must not be None")
            missing = [c for c in required if c not in frame.columns]
            if missing:
                raise ValueError(f"{name} is missing required columns: {missing}")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _require_loaded(self) -> None:
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Integration (join + High Value filter only)
    # ------------------------------------------------------------------ #
    def data_integration(self) -> pd.DataFrame:
        """Join store dimension, sales detail and warehouse tables; keep High Value stores.

        Rows are not cleansed here; cleansing is performed by cleanse().
        """
        self._require_loaded()

        # Store dimension: keep High Value stores only.
        store = self._store_df.copy()
        store = store[store["a_value_type"].astype(str).str.strip() == HIGH_VALUE_TYPE]
        store = store.drop_duplicates(subset=["store_key"])

        # Sales detail: type conversion only.
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        # Join store dimension and sales detail via store_key.
        # Keep the sales table's own store_id when present; otherwise take it from the store dimension.
        if "store_id" in sales.columns:
            store_part = store.drop(columns=["store_id"])
        else:
            store_part = store
        joined = sales.merge(store_part, on="store_key", how="inner")

        # Link sales detail with warehouse information via biz_id (keep unmatched sales rows).
        wh = self._warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        joined = joined.merge(wh, on="biz_id", how="left")
        joined["git_repo"] = joined["git_repo"].fillna(DEFAULT_WAREHOUSE)

        joined = joined.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Cleansing
    # ------------------------------------------------------------------ #
    def cleanse(self, df: pd.DataFrame) -> pd.DataFrame:
        """Missing-value handling, outlier filtering and deduplication."""
        if df is None or df.empty:
            return df.copy() if df is not None else pd.DataFrame()
        d = df.copy()

        # Missing values: default brand name, drop NULL amounts / dates.
        if "brand_name" not in d.columns:
            d["brand_name"] = None
        brand = d["brand_name"].astype(object)
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        d["brand_name"] = brand.mask(blank, DEFAULT_BRAND_NAME)

        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d[d["amount"].notna() & d["trans_date"].notna()]

        # Outliers: non-positive amounts and transactions before store opening.
        d = d[d["amount"] > 0]
        if "opening_date" in d.columns:
            d["opening_date"] = pd.to_datetime(d["opening_date"], errors="coerce")
            before_open = d["opening_date"].notna() & (d["trans_date"] < d["opening_date"])
            d = d[~before_open]

        # Deduplication on biz_id + trans_date + store_id, keeping the latest record.
        d = d.sort_values("trans_date", ascending=False, kind="mergesort")
        d = d.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        d = d.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return d.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """One row per store with recency (days), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("trans_date", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        span_days = (agg["last_date"] - agg["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0)
        recency = (now - agg["last_date"]).dt.days

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"],
                "recency": recency.astype(int),
                "frequency": (agg["txn_count"] / months).round(4),
                "monetary": (agg["total_amount"] / months).round(4),
            }
        )
        return result[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Time-series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """Decompose each store's monthly amount series.

        Output per store:
          trend    - linear slope of the trend component (amount change per month)
          seasonal - standard deviation of the seasonal component
          residual - standard deviation of the residual component
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        rows = []
        for sid, grp in d.groupby("store_id", sort=True):
            monthly = grp.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            trend, seasonal, residual = _decompose_monthly(monthly)
            if len(trend) >= 2:
                slope = float(np.polyfit(np.arange(len(trend)), trend, 1)[0])
            else:
                slope = 0.0
            rows.append(
                {
                    "store_id": sid,
                    "trend": slope,
                    "seasonal": float(np.std(seasonal)) if len(seasonal) else 0.0,
                    "residual": float(np.std(residual)) if len(residual) else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """Combine RFM monetary level and STL trend slope into value_tag per store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            dec = decomp_df[["store_id", "trend"]]
        else:
            dec = pd.DataFrame({"store_id": pd.Series(dtype=object), "trend": pd.Series(dtype=float)})
        merged = base.merge(dec, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(0.0)

        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        ratio = np.divide(trend, monetary, out=np.zeros_like(trend), where=monetary > 0)

        tags = np.select(
            [ratio > TREND_RATIO_THRESHOLD, ratio < -TREND_RATIO_THRESHOLD],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"], "value_tag": tags})[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def _resolve_cuts(self, name: str, values: np.ndarray, lower_is_better: bool) -> Tuple[float, float]:
        high_cfg, medium_cfg = self.thresholds.get(name, (None, None))
        if high_cfg is not None and medium_cfg is not None:
            return float(high_cfg), float(medium_cfg)
        if lower_is_better:
            return float(np.quantile(values, 1 / 3)), float(np.quantile(values, 2 / 3))
        return float(np.quantile(values, 2 / 3)), float(np.quantile(values, 1 / 3))

    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Assign R/F/M tiers (1-3) and one of the 8 RFM segment types per store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=SEGMENT_COLUMNS)

        d = rfm_df[RFM_COLUMNS].copy().reset_index(drop=True)
        rec = d["recency"].astype(float).to_numpy()
        freq = d["frequency"].astype(float).to_numpy()
        mon = d["monetary"].astype(float).to_numpy()

        r_hi, r_mid = self._resolve_cuts("recency", rec, lower_is_better=True)
        f_hi, f_mid = self._resolve_cuts("frequency", freq, lower_is_better=False)
        m_hi, m_mid = self._resolve_cuts("monetary", mon, lower_is_better=False)

        r_score = _score(rec, r_hi, r_mid, lower_is_better=True)
        f_score = _score(freq, f_hi, f_mid, lower_is_better=False)
        m_score = _score(mon, m_hi, m_mid, lower_is_better=False)

        d["R_score"] = r_score
        d["F_score"] = f_score
        d["M_score"] = m_score
        d["segment"] = [
            SEGMENT_MAP[(r == 3, f == 3, m == 3)] for r, f, m in zip(r_score, f_score, m_score)
        ]
        return d[SEGMENT_COLUMNS]

    # ------------------------------------------------------------------ #
    # Statistics and filtering
    # ------------------------------------------------------------------ #
    def segment_statistics(self, df: pd.DataFrame) -> pd.DataFrame:
        return compute_segment_statistics(df)

    @staticmethod
    def filter_by_segment(df: pd.DataFrame, segment: str) -> pd.DataFrame:
        if df is None or df.empty:
            return df
        return df[df["segment"] == segment].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Pipeline
    # ------------------------------------------------------------------ #
    def process_all(self) -> pd.DataFrame:
        """Run the whole pipeline; returns one row per cleansed High Value transaction."""
        joined = self.data_integration()
        cleaned = self.cleanse(joined)
        if cleaned.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = cleaned.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]], on="store_id", how="left"
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"{DETAIL_BASE_URL}?store_key={key}&store_id={sid}&biz_id={biz}&trans_date={day}"
            for key, sid, biz, day in zip(result["store_key"], result["store_id"], result["biz_id"], dates)
        ]
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
