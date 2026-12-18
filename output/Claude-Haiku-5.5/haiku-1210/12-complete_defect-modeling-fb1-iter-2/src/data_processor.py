"""Data cleansing, feature engineering, RFM segmentation and value tagging."""
from datetime import datetime

import numpy as np
import pandas as pd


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
VALUE_TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_COLUMNS = [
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


def _stl_components(values, period=12, iterations=2):
    """Simplified STL decomposition implemented with pandas/numpy.

    Trend is extracted with centred moving averages (LOESS approximation).
    The seasonal component is the per-position cycle mean centred so that it
    sums to zero over one period. Returns (trend, seasonal, residual) arrays
    with trend + seasonal + residual == values.
    """
    values = np.asarray(values, dtype=float)
    n = len(values)
    if period < 2 or n < 2 * period:
        window = max(1, min(n, 3))
        trend = pd.Series(values).rolling(window=window, center=True, min_periods=1).mean().to_numpy()
        seasonal = np.zeros(n)
        residual = values - trend
        return trend, seasonal, residual

    positions = np.arange(n) % period
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(iterations):
        detrended = values - trend
        # Mean of the detrended values at each seasonal position.
        position_means = np.array(
            [detrended[positions == k].mean() for k in range(period)], dtype=float
        )
        position_means = position_means - position_means.mean()  # zero-mean seasonality
        seasonal = position_means[positions]
        deseasonalised = values - seasonal
        trend = pd.Series(deseasonalised).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
        trend = pd.Series(trend).rolling(window=3, center=True, min_periods=1).mean().to_numpy()
    residual = values - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Loads simulated tables, cleanses them and computes store analytics."""

    HIGH_VALUE_TYPE = "High Value"
    DEFAULT_BRAND_NAME = "Unknown Brand"
    DEFAULT_GIT_REPO = "UNKNOWN"
    TREND_TOLERANCE = 0.05
    DETAIL_BASE_URL = "https://retail-analytics.local/details"

    # Configurable industry thresholds for RFM tiers (score 3 = high tier).
    RFM_THRESHOLDS = {
        "recency_high_max_days": 90,
        "recency_mid_max_days": 365,
        "frequency_high_min": 1.0,
        "frequency_mid_min": 0.5,
        "monetary_high_min": 2000.0,
        "monetary_mid_min": 800.0,
    }

    # Key: (R is high, F is high, M is high)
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

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._integrated_df = None

    # ------------------------------------------------------------------ loading
    @staticmethod
    def _check_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} must not be None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} is missing columns: {missing}")

    def _clean_brand(self, series):
        values = series.astype("object")
        empty_mask = values.isna() | values.astype(str).str.strip().eq("")
        return values.where(~empty_mask, self.DEFAULT_BRAND_NAME)

    def load_data(self, store_df, sales_df, warehouse_df):
        self._check_columns(store_df, STORE_COLUMNS, "store_df")
        self._check_columns(sales_df, SALES_COLUMNS, "sales_df")
        self._check_columns(warehouse_df, WAREHOUSE_COLUMNS, "warehouse_df")

        store = store_df.copy()
        store["brand_name"] = self._clean_brand(store["brand_name"])
        store["a_value_type"] = store["a_value_type"].astype(str).str.strip()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        sales = sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        warehouse = warehouse_df.copy()
        warehouse["git_repo"] = warehouse["git_repo"].fillna(self.DEFAULT_GIT_REPO)

        self._store_df = store
        self._sales_df = sales
        self._warehouse_df = warehouse
        self._integrated_df = None

    # -------------------------------------------------------- integration/cleanse
    def data_integration(self):
        """Join, clean, deduplicate and filter the loaded tables."""
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

        stores = self._store_df[self._store_df["a_value_type"] == self.HIGH_VALUE_TYPE]

        sales = self._sales_df.dropna(subset=["amount", "trans_date", "store_key", "biz_id"])
        sales = sales[sales["amount"] > 0]

        joined = sales.merge(stores, on="store_key", how="inner")
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"])
        joined = joined.merge(warehouse, on="biz_id", how="left")
        joined["git_repo"] = joined["git_repo"].fillna(self.DEFAULT_GIT_REPO)

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest
        # record (first row after sorting trans_date descending).
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        joined = joined.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

        self._integrated_df = joined
        return joined.copy()

    # ----------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        """Compute recency, monthly frequency and monthly monetary per store."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"].to_numpy(),
                "recency": recency.to_numpy(),
                "frequency": (agg["tx_count"] / months).to_numpy(dtype=float),
                "monetary": (agg["total_amount"] / months).to_numpy(dtype=float),
            }
        )
        return result[RFM_COLUMNS]

    # ------------------------------------------------------- time series
    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()

        rows = []
        for store_id, group in data.groupby("store_id"):
            # Monthly transaction amount total, on the same scale as `monetary`.
            monthly = group.groupby("month")["amount"].sum().sort_index()
            full_index = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            monthly = monthly.reindex(full_index, fill_value=0.0)
            trend, seasonal, residual = _stl_components(monthly.to_numpy(dtype=float), period=12)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store by the relative size of its STL trend component."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=VALUE_TAG_COLUMNS)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        trend = merged["trend"].fillna(0.0).astype(float).to_numpy()
        monetary = merged["monetary"].astype(float).to_numpy()
        safe_monetary = np.where(monetary > 0, monetary, 1.0)
        ratio = np.where(monetary > 0, trend / safe_monetary, 0.0)

        tol = self.TREND_TOLERANCE
        tags = np.select(
            [ratio > tol, ratio < -tol],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame(
            {"store_id": merged["store_id"].to_numpy(), "value_tag": tags}
        )[VALUE_TAG_COLUMNS]

    # ------------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        """Add R/F/M scores (1-3) and the 8-type RFM segment."""
        out = rfm_df.copy()
        t = self.RFM_THRESHOLDS

        recency = pd.to_numeric(out["recency"], errors="coerce").fillna(np.inf).to_numpy(dtype=float)
        frequency = pd.to_numeric(out["frequency"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
        monetary = pd.to_numeric(out["monetary"], errors="coerce").fillna(0.0).to_numpy(dtype=float)

        out["R_score"] = np.select(
            [recency <= t["recency_high_max_days"], recency <= t["recency_mid_max_days"]],
            [3, 2],
            default=1,
        ).astype(int)
        out["F_score"] = np.select(
            [frequency >= t["frequency_high_min"], frequency >= t["frequency_mid_min"]],
            [3, 2],
            default=1,
        ).astype(int)
        out["M_score"] = np.select(
            [monetary >= t["monetary_high_min"], monetary >= t["monetary_mid_min"]],
            [3, 2],
            default=1,
        ).astype(int)

        segments = [
            self.SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"].tolist(), out["F_score"].tolist(), out["M_score"].tolist())
        ]
        out["segment"] = segments
        return out

    # ------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metrics_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        store_level = segmented[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = integrated.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        date_text = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            self.DETAIL_BASE_URL
            + "?store_id="
            + result["store_id"].astype(str)
            + "&biz_id="
            + result["biz_id"].astype(str)
            + "&trans_date="
            + date_text.astype(str)
        )
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
