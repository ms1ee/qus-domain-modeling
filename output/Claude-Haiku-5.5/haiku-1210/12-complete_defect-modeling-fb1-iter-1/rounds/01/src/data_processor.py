"""Data cleansing, feature engineering, RFM segmentation and time-series analysis."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
DETAIL_BASE_URL = "https://retail-analytics.local/stores"

# Default industry thresholds (configurable through set_thresholds).
# recency: days since last transaction (lower is better)
# frequency: average monthly transactions (higher is better)
# monetary: average monthly transaction amount (higher is better)
DEFAULT_THRESHOLDS = {
    "recency": {"high": 30.0, "low": 90.0},
    "frequency": {"high": 4.0, "low": 1.5},
    "monetary": {"high": 3000.0, "low": 1000.0},
}

# Key: (R is high, F is high, M is high) -> segment name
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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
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


# ---------------------------------------------------------------------- #
# STL helpers (pure numpy / pandas implementation of the STL idea)
# ---------------------------------------------------------------------- #
def _odd(k):
    k = int(k)
    return k if k % 2 == 1 else k + 1


def _loess_1d(y, window):
    """Tricube-weighted local linear regression on an equally spaced series."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return np.array([], dtype=float)
    if n == 1:
        return y.copy()
    w = min(max(int(window), 2), n)
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        dist = np.abs(x - i)
        h = np.partition(dist, w - 1)[w - 1]
        if h == 0:
            out[i] = y[i]
            continue
        u = dist / (h * 1.000001)
        weights = np.clip(1.0 - np.abs(u) ** 3, 0.0, None) ** 3
        if weights.sum() <= 0:
            out[i] = y[i]
            continue
        design = np.column_stack([np.ones(n), x - i])
        sw = np.sqrt(weights)
        coef, _, _, _ = np.linalg.lstsq(design * sw[:, None], y * sw, rcond=None)
        out[i] = coef[0]
    return out


def _stl(y, period=12):
    """Simplified STL decomposition returning (trend, seasonal, residual)."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 4:
        return y.copy(), np.zeros(n), np.zeros(n)

    p = period if n >= 2 * period else max(2, n // 2)
    seasonal_window = 7
    trend_window = _odd(max(3, int(1.5 * p) + 1))

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(2):  # inner loop iterations
        detrended = y - trend
        cycle = np.empty(n, dtype=float)
        for k in range(p):
            sub = detrended[k::p]
            cycle[k::p] = _loess_1d(sub, seasonal_window)
        low = (
            pd.Series(cycle)
            .rolling(p, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        seasonal = cycle - low
        trend = _loess_1d(y - seasonal, trend_window)

    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full cleansing / analytics pipeline on loaded tables."""

    def __init__(self, thresholds=None):
        self.thresholds = {dim: dict(cfg) for dim, cfg in DEFAULT_THRESHOLDS.items()}
        if thresholds:
            for dim, cfg in thresholds.items():
                self.set_thresholds(dim, cfg["high"], cfg["low"])
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ #
    # Configuration and loading
    # ------------------------------------------------------------------ #
    def set_thresholds(self, dimension, high_threshold, low_threshold):
        if dimension not in self.thresholds:
            raise ValueError(f"Unknown RFM dimension: {dimension}")
        self.thresholds[dimension] = {
            "high": float(high_threshold),
            "low": float(low_threshold),
        }

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = (
            warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        )
        self.processed_df = None

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Cleansing
    # ------------------------------------------------------------------ #
    def _clean_stores(self):
        stores = self.store_df.copy()
        brand = stores["brand_name"]
        missing = brand.isna() | (brand.astype(str).str.strip() == "")
        stores.loc[missing, "brand_name"] = DEFAULT_BRAND
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[stores["a_value_type"] == HIGH_VALUE]
        return stores

    def _clean_sales(self):
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key", "biz_id"])
        return sales

    def data_integration(self):
        """Join, filter, clean and deduplicate the loaded tables."""
        self._require_loaded()
        stores = self._clean_stores()
        sales = self._clean_sales()
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])

        joined = sales.merge(stores, on="store_key", how="inner")
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering: non-positive amounts and pre-opening transactions.
        joined = joined[
            (joined["amount"] > 0) & (joined["trans_date"] >= joined["opening_date"])
        ]

        # Deduplication on composite key, keeping the latest transaction.
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        joined = joined.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    @staticmethod
    def _prepare_series_frame(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"])
        return data

    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        data = self._prepare_series_frame(df)
        now = datetime.now()
        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            recency = max(int((now - last).days), 0)
            months = max((last - first).days / 30.0, 1.0)
            frequency = len(group) / months
            monetary = group["amount"].sum() / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    def time_series_decomposition(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=["store_id", "trend", "seasonal", "residual"])
        data = self._prepare_series_frame(df)
        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"].resample("MS").sum()
            )
            full_index = pd.date_range(
                monthly.index.min(), monthly.index.max(), freq="MS"
            )
            monthly = monthly.reindex(full_index, fill_value=0.0)
            trend, seasonal, residual = _stl(monthly.to_numpy(dtype=float))
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(
            rows, columns=["store_id", "trend", "seasonal", "residual"]
        )

    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store with a value tag from RFM metrics and STL trend."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)
        decomp = decomp_df[["store_id", "trend"]] if decomp_df is not None else None
        merged = rfm_df[["store_id", "recency", "monetary"]].copy()
        if decomp is not None and not decomp.empty:
            merged = merged.merge(decomp, on="store_id", how="left")
        else:
            merged["trend"] = 0.0
        merged["trend"] = merged["trend"].fillna(0.0)

        tags = []
        for row in merged.itertuples(index=False):
            base = max(abs(float(row.monetary)), 1e-9)
            ratio = float(row.trend) / base
            if ratio > 0.05 and row.recency <= 30:
                tag = "Growth High Value"
            elif ratio < -0.05 or row.recency > 90:
                tag = "Potential High Value"
            else:
                tag = "Stable High Value"
            tags.append(tag)

        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def _score(self, dimension, value):
        cfg = self.thresholds[dimension]
        if dimension == "recency":  # lower is better
            if value <= cfg["high"]:
                return 3
            if value <= cfg["low"]:
                return 2
            return 1
        # frequency / monetary: higher is better
        if value >= cfg["high"]:
            return 3
        if value >= cfg["low"]:
            return 2
        return 1

    def rfm_segmentation(self, rfm_df):
        columns = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)
        result = rfm_df.copy()
        result["R_score"] = [self._score("recency", v) for v in result["recency"]]
        result["F_score"] = [self._score("frequency", v) for v in result["frequency"]]
        result["M_score"] = [self._score("monetary", v) for v in result["monetary"]]
        result["segment"] = [
            SEGMENT_MAP[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(result["R_score"], result["F_score"], result["M_score"])
        ]
        return result

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        self._require_loaded()
        joined = self.data_integration()
        if joined.empty:
            self.processed_df = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self.processed_df

        base = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)[["store_id", "segment"]]

        result = joined.merge(rfm, on="store_id", how="left")
        result = result.merge(segments, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_text = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_BASE_URL
            + "/"
            + result["store_id"].astype(str)
            + "/transactions?trans_date="
            + date_text
        )
        result = result.reset_index(drop=True)
        self.processed_df = result
        return result
