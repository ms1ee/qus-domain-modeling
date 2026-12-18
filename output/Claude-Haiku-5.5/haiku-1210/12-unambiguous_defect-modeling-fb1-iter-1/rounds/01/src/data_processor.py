"""
Data extraction integration, cleansing, feature engineering, RFM segmentation
and high-value label generation for high-value retail brand store analytics.
"""

from typing import Optional

import numpy as np
import pandas as pd

HIGH_VALUE_LABEL = "High Value"
RELEVANT_PRIVATE_DOMAIN_TYPES = [
    "Enterprise WeChat",
    "Mini Program",
    "Official Account",
    "Membership Community",
]
DEFAULT_BRAND_NAME = "Unknown Brand"
DAYS_PER_MONTH = 30
DETAIL_LINK_PREFIX = "git://"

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

INTEGRATED_COLUMNS = [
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
]

PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Integrates, cleanses and enriches store sales data."""

    # Recency in days: score 3 if <= first value, score 2 if <= second value, else 1.
    RECENCY_THRESHOLDS = (30, 90)
    # Frequency in transactions per month: score 3 if >= first, 2 if >= second, else 1.
    FREQUENCY_THRESHOLDS = (4.0, 2.0)
    # Monetary in average monthly amount: score 3 if >= first, 2 if >= second, else 1.
    MONETARY_THRESHOLDS = (2000.0, 500.0)
    # Trend level relative to average monthly amount.
    TREND_GROWTH_RATIO = 1.05
    TREND_STABLE_RATIO = 0.95
    STL_PERIOD = 12

    def __init__(self):
        self._store_df: Optional[pd.DataFrame] = None
        self._sales_df: Optional[pd.DataFrame] = None
        self._warehouse_df: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------
    # Data loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three simulated source tables."""
        self._store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self._sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self._warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    def data_integration(self) -> pd.DataFrame:
        """
        Join store dimension, sales detail and warehouse tables, keep only
        high-value stores of relevant private domain types, and cleanse the data.
        """
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        # Store dimension: missing value handling and conditional filtering.
        stores = self._store_df.copy()
        brand = stores["brand_name"].astype("object")
        valid_brand = brand.notna() & (brand.astype(str).str.strip() != "")
        stores["brand_name"] = brand.where(valid_brand, DEFAULT_BRAND_NAME)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE_LABEL)
            & (stores["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES))
        ]

        # Sales detail: missing value handling and outlier filtering.
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna() & sales["trans_date"].notna()]
        sales = sales[sales["amount"] > 0]

        # Warehouse: one record per business group.
        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")

        # Multi-table join: store_key, then biz_id.
        df = sales.merge(stores, on="store_key", how="inner")
        df = df[df["trans_date"] >= df["opening_date"]]
        df = df.merge(warehouse, on="biz_id", how="inner")

        # Deduplication on composite key, keeping the latest record.
        df = df.sort_values("trans_date", ascending=False)
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        df = df.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return df

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Compute per-store RFM metrics.
        recency: days between now and the latest transaction.
        frequency: average monthly transaction count.
        monetary: average monthly transaction amount.
        """
        now = datetime_now()
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce").astype(float)

        grouped = data.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            trans_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days.astype(float)
        grouped["months"] = (span_days / DAYS_PER_MONTH).clip(lower=1.0)
        grouped["recency"] = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(int)
        grouped["frequency"] = grouped["trans_count"].astype(float) / grouped["months"]
        grouped["monetary"] = grouped["total_amount"] / grouped["months"]

        return grouped[columns].reset_index(drop=True)

    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        STL-style decomposition of each store's monthly transaction amount.
        Returns the latest trend, seasonal and residual component per store.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce").astype(float)

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby(group["trans_date"].dt.to_period("M"))["amount"].sum()
            month_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(month_index, fill_value=0.0).astype(float)
            values = series.to_numpy()
            months = np.asarray(series.index.month)

            trend, seasonal, residual = _stl_decompose(values, months, self.STL_PERIOD)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })

        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """
        Generate value_tag per store by comparing the latest STL trend level
        with the store's average monthly amount (monetary).
        """
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]] if decomp_df is not None and not decomp_df.empty
            else pd.DataFrame(columns=["store_id", "trend"]),
            on="store_id",
            how="left",
        )
        merged["monetary"] = merged["monetary"].astype(float)
        merged["trend"] = merged["trend"].astype(float).fillna(merged["monetary"])

        monetary = merged["monetary"].to_numpy()
        trend = merged["trend"].to_numpy()
        ratio = np.divide(trend, monetary, out=np.zeros_like(trend), where=monetary > 0)

        tags = np.select(
            [
                monetary <= 0,
                ratio >= self.TREND_GROWTH_RATIO,
                ratio >= self.TREND_STABLE_RATIO,
            ],
            [
                "Potential High Value",
                "Growth High Value",
                "Stable High Value",
            ],
            default="Potential High Value",
        )
        merged["value_tag"] = tags
        return merged[columns].reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Score R, F, M into tiers 1-3 (3 = best) and assign one of 8 segments."""
        result = rfm_df.copy().reset_index(drop=True)

        recency = result["recency"].to_numpy(dtype=float)
        frequency = result["frequency"].to_numpy(dtype=float)
        monetary = result["monetary"].to_numpy(dtype=float)

        r_t1, r_t2 = self.RECENCY_THRESHOLDS
        f_t1, f_t2 = self.FREQUENCY_THRESHOLDS
        m_t1, m_t2 = self.MONETARY_THRESHOLDS

        # Recency: a smaller number of days is better.
        result["R_score"] = np.select([recency <= r_t1, recency <= r_t2], [3, 2], default=1).astype(int)
        result["F_score"] = np.select([frequency >= f_t1, frequency >= f_t2], [3, 2], default=1).astype(int)
        result["M_score"] = np.select([monetary >= m_t1, monetary >= m_t2], [3, 2], default=1).astype(int)

        segments = []
        for r, f, m in zip(result["R_score"].tolist(), result["F_score"].tolist(),
                           result["M_score"].tolist()):
            key = (bool(r == 3), bool(f == 3), bool(m == 3))
            segments.append(SEGMENT_MAP[key])
        result["segment"] = segments
        return result

    def segment_statistics(self, df: pd.DataFrame) -> pd.DataFrame:
        """Store count proportion and transaction amount contribution per segment."""
        columns = ["segment", "store_count", "store_ratio", "transaction_count",
                   "transaction_amount", "amount_ratio"]
        if df is None or df.empty or "segment" not in df.columns:
            return pd.DataFrame(columns=columns)

        total_stores = df["store_id"].nunique()
        total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())

        grouped = df.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            transaction_count=("amount", "size"),
            transaction_amount=("amount", "sum"),
        ).reset_index()

        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = (
            grouped["transaction_amount"] / total_amount if total_amount > 0 else 0.0
        )
        grouped = grouped.sort_values("store_count", ascending=False).reset_index(drop=True)
        return grouped[columns]

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self) -> pd.DataFrame:
        """Run the whole pipeline on loaded data; one row per transaction."""
        integrated = self.data_integration()
        result_columns = INTEGRATED_COLUMNS + PROCESSED_EXTRA_COLUMNS
        if integrated.empty:
            return pd.DataFrame(columns=result_columns)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(
            rfm[["store_id", "recency", "frequency", "monetary"]], on="store_id", how="left"
        )
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            DETAIL_LINK_PREFIX
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/transactions/"
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )

        return result.reset_index(drop=True)


def datetime_now() -> pd.Timestamp:
    """Current timestamp (datetime.now())."""
    from datetime import datetime
    return pd.Timestamp(datetime.now())


def _moving_average_trend(values: np.ndarray, period: int) -> np.ndarray:
    """Centered moving-average smoother used as the trend (LOESS replacement)."""
    n = len(values)
    window = min(period, n)
    if window < 2:
        return values.astype(float).copy()
    return (
        pd.Series(values, dtype=float)
        .rolling(window=window, center=True, min_periods=1)
        .mean()
        .to_numpy()
    )


def _stl_decompose(values: np.ndarray, months: np.ndarray, period: int):
    """
    Simplified STL-style decomposition without external dependencies.
    trend: centered moving average smoother of the deseasonalised series.
    seasonal: mean detrended value per calendar month (centred), only when at least
    two full periods are available.
    residual: values - trend - seasonal.
    """
    n = len(values)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty, empty

    month_idx = (np.asarray(months, dtype=int) - 1) % 12
    seasonal = np.zeros(n, dtype=float)
    trend = _moving_average_trend(values, period)

    if n >= 2 * period:
        for _ in range(2):  # inner loop refinement, as in STL
            deseasonal = values - seasonal
            trend = _moving_average_trend(deseasonal, period)
            detrended = values - trend
            means = np.zeros(12, dtype=float)
            for m in range(12):
                mask = month_idx == m
                means[m] = detrended[mask].mean() if np.any(mask) else 0.0
            means -= means.mean()
            seasonal = means[month_idx]
    residual = values - trend - seasonal
    return trend, seasonal, residual
