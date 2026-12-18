"""Data cleansing, feature engineering, RFM segmentation and reporting pipeline."""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

TARGET_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_GIT_REPO = "Unknown Warehouse"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
DETAIL_LINK_BASE = "https://ops.retail-analytics.example.com/stores"

# Configurable RFM thresholds.
#   recency_days: days since last transaction; score 3 if <= high, 2 if <= medium, else 1
#   frequency:    average monthly transactions; score 3 if >= high, 2 if >= medium, else 1
#   monetary:     average monthly transaction amount; score 3 if >= high, 2 if >= medium, else 1
DEFAULT_RFM_THRESHOLDS = {
    "recency_days": {"high": 90, "medium": 180},
    "frequency": {"high": 0.8, "medium": 0.4},
    "monetary": {"high": 800.0, "medium": 400.0},
}

# Trend-to-average ratio used for value tags.
GROWTH_RATIO = 1.05
DECLINE_RATIO = 0.95

STL_PERIOD = 12
STL_INNER_ITERATIONS = 2

# (R is high, F is high, M is high) -> segment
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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "biz_id",
    "git_repo",
    "trans_date",
    "amount",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _prepare_transactions(df: pd.DataFrame) -> pd.DataFrame:
    """Return store_id, trans_date (datetime), amount (numeric) without invalid rows."""
    data = df[["store_id", "trans_date", "amount"]].copy()
    data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
    data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
    return data.dropna(subset=["store_id", "trans_date", "amount"])


def _moving_average_trend(values: np.ndarray, period: int) -> np.ndarray:
    """Centered moving average (2x MA for even periods) used as the trend estimate."""
    series = pd.Series(values, dtype=float)
    if period % 2 == 0:
        ma = series.rolling(period, center=True).mean().rolling(2, center=True).mean()
    else:
        ma = series.rolling(period, center=True).mean()
    ma = ma.interpolate(limit_direction="both").bfill().ffill()
    ma = ma.fillna(float(np.mean(values)))
    return ma.to_numpy(dtype=float)


def _seasonal_component(detrended: np.ndarray, period: int) -> np.ndarray:
    """Average the detrended values by seasonal phase and center the pattern."""
    n = len(detrended)
    idx = np.arange(n) % period
    pattern = np.zeros(period, dtype=float)
    for k in range(period):
        mask = idx == k
        pattern[k] = detrended[mask].mean() if np.any(mask) else 0.0
    pattern -= pattern.mean()
    return pattern[idx]


def _stl_components(values: np.ndarray) -> tuple[float, float, float]:
    """Simplified STL-style decomposition (pandas/numpy only).

    Returns the last trend, seasonal and residual values of the series.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 4:
        level = float(y.mean())
        return level, 0.0, float(y[-1] - level)

    period = min(STL_PERIOD, n // 2)
    if period < 2:
        period = 2

    seasonal = np.zeros(n, dtype=float)
    trend = np.full(n, float(y.mean()))
    for _ in range(STL_INNER_ITERATIONS):
        trend = _moving_average_trend(y - seasonal, period)
        seasonal = _seasonal_component(y - trend, period)
    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


def _score_higher_better(values: pd.Series, cfg: dict) -> np.ndarray:
    return np.where(
        values >= cfg["high"],
        3,
        np.where(values >= cfg["medium"], 2, 1),
    )


def _score_lower_better(values: pd.Series, cfg: dict) -> np.ndarray:
    return np.where(
        values <= cfg["high"],
        3,
        np.where(values <= cfg["medium"], 2, 1),
    )


class DataProcessor:
    """Runs cleansing, integration, feature engineering and segmentation."""

    def __init__(self, rfm_thresholds: dict | None = None):
        self.rfm_thresholds = {k: dict(v) for k, v in DEFAULT_RFM_THRESHOLDS.items()}
        if rfm_thresholds:
            for key, value in rfm_thresholds.items():
                if key in self.rfm_thresholds:
                    self.rfm_thresholds[key].update(value)
        self.store_df: pd.DataFrame | None = None
        self.sales_df: pd.DataFrame | None = None
        self.warehouse_df: pd.DataFrame | None = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    # Integration and cleansing
    # ------------------------------------------------------------------
    def data_integration(self) -> pd.DataFrame:
        """Join, cleanse, filter (High Value only) and deduplicate the loaded tables."""
        self._ensure_loaded()
        stores = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouses = self.warehouse_df.copy()

        # Store dimension: fill missing brand names and keep only High Value stores.
        stores["brand_name"] = stores["brand_name"].fillna(DEFAULT_BRAND_NAME)
        blank_brand = stores["brand_name"].astype(str).str.strip() == ""
        stores.loc[blank_brand, "brand_name"] = DEFAULT_BRAND_NAME
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[stores["a_value_type"] == TARGET_VALUE_TYPE]

        # Sales detail: type conversion, NULL amount removal, non-positive amount removal.
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]

        # Join sales with store dimension via store_key.
        stores_dim = stores.rename(columns={"store_id": "store_id_dim"})
        merged = sales.merge(stores_dim, on="store_key", how="inner")
        if "store_id" in merged.columns:
            merged["store_id"] = merged["store_id"].fillna(merged["store_id_dim"])
        else:
            merged["store_id"] = merged["store_id_dim"]
        merged = merged.drop(columns=["store_id_dim"])

        # Remove transactions earlier than the store opening date.
        before_opening = merged["opening_date"].notna() & (
            merged["trans_date"] < merged["opening_date"]
        )
        merged = merged[~before_opening]

        # Join with warehouse information via biz_id.
        warehouses = warehouses[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"], keep="first")
        merged = merged.merge(warehouses, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(DEFAULT_GIT_REPO)

        # Deduplicate by composite key, keeping the latest trans_date (first after descending sort).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        merged = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """One row per store: store_id, recency, frequency (avg monthly count), monetary (avg monthly amount)."""
        data = _prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        stats = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((stats["last_date"] - stats["first_date"]).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        stats["recency"] = (now - stats["last_date"]).dt.days.clip(lower=0)
        stats["frequency"] = stats["tx_count"] / months
        stats["monetary"] = stats["total_amount"] / months
        return stats[RFM_COLUMNS].reset_index(drop=True)

    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """STL-style decomposition of each store's monthly transaction amount."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = _prepare_transactions(df)
        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
            )
            trend, seasonal, residual = _stl_components(monthly.to_numpy(dtype=float))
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
        """Tag each store by comparing its STL trend level with its average monthly amount."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        monetary = merged["monetary"].where(merged["monetary"] > 0)
        ratio = (merged["trend"] / monetary).fillna(1.0)
        tags = np.select(
            [ratio >= GROWTH_RATIO, ratio <= DECLINE_RATIO],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Add R_score, F_score, M_score (1-3) and the 8-way segment label."""
        result = rfm_df.copy()
        t = self.rfm_thresholds
        result["R_score"] = _score_lower_better(result["recency"], t["recency_days"])
        result["F_score"] = _score_higher_better(result["frequency"], t["frequency"])
        result["M_score"] = _score_higher_better(result["monetary"], t["monetary"])
        result["segment"] = [
            SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(result["R_score"], result["F_score"], result["M_score"])
        ]
        return result

    # ------------------------------------------------------------------
    # Full pipeline
    # ------------------------------------------------------------------
    def process_all(self) -> pd.DataFrame:
        """Run the whole pipeline; one output row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        rfm = self.calculate_rfm_metrics(integrated)
        decomp = self.time_series_decomposition(integrated)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)[["store_id", "segment"]]

        store_profile = rfm.merge(segments, on="store_id", how="inner").merge(
            tags, on="store_id", how="inner"
        )
        result = integrated.merge(store_profile, on="store_id", how="inner")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_text = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + "/"
            + result["store_id"].astype(str)
            + "/transactions?trans_date="
            + date_text
        )
        result = result.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return result.reset_index(drop=True)
