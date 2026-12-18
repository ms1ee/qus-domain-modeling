"""Data extraction integration, cleansing, RFM analysis, STL decomposition and value tagging."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_LABEL = "High Value"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Member", "Community", "Mini Program"]
DEFAULT_BRAND_NAME = "Unknown Brand"

STL_PERIOD = 12
TREND_GROWTH_RATIO = 1.05
TREND_DECLINE_RATIO = 0.95

# Configurable industry-style thresholds.
# Recency is in days (lower is better); frequency is average monthly transactions;
# monetary is average monthly transaction amount (higher is better).
RFM_THRESHOLDS = {
    "recency": {"high": 90, "mid": 180},
    "frequency": {"high": 1.0, "mid": 0.5},
    "monetary": {"high": 2000.0, "mid": 800.0},
}

# Key: (R is high, F is high, M is high)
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

INTEGRATED_COLUMNS = [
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
]
PROCESSED_COLUMNS = INTEGRATED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _is_blank(value):
    if isinstance(value, str):
        return value.strip() == ""
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _normalize_key(series):
    """Convert key values to stripped strings; missing values stay missing."""
    out = series.astype(object).where(series.notna(), None)
    return out.map(lambda v: None if v is None else str(v).strip())


def _odd_at_least(value, minimum=3):
    v = max(int(np.ceil(value)), minimum)
    return v if v % 2 == 1 else v + 1


def _loess_smooth(x, y, window):
    """Local weighted linear regression (LOESS) with tricube weights."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return np.array([], dtype=float)
    window = int(min(max(window, 1), n))
    out = np.empty(n, dtype=float)
    for i in range(n):
        dist = np.abs(x - x[i])
        idx = np.argsort(dist, kind="stable")[:window]
        d = dist[idx]
        h = d.max() * 1.0001 + 1e-12
        w = (1.0 - np.clip(d / h, 0.0, 1.0) ** 3) ** 3
        xs = x[idx]
        ys = y[idx]
        sw = w.sum()
        if sw <= 0:
            out[i] = ys.mean()
            continue
        mx = (w * xs).sum() / sw
        my = (w * ys).sum() / sw
        sxx = (w * (xs - mx) ** 2).sum()
        if window < 3 or sxx < 1e-12:
            out[i] = my
        else:
            b = (w * (xs - mx) * (ys - my)).sum() / sxx
            out[i] = my + b * (x[i] - mx)
    return out


def _stl_decompose(y, inner_iter=2):
    """Simplified STL decomposition (Loess-based) returning trend, seasonal, residual arrays."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.array([], dtype=float)
        return empty, empty, empty
    if n < 4:
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
        return trend, seasonal, y - trend

    period = STL_PERIOD if n >= 2 * STL_PERIOD else max(2, n // 2)
    seasonal_window = 7
    trend_window = _odd_at_least(np.ceil(1.5 * period / (1 - 1.5 / seasonal_window)), 3)
    trend_window = min(trend_window, n)
    low_window = period if period % 2 == 1 else period + 1

    x = np.arange(n, dtype=float)
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner_iter):
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            if idx.size == 0:
                continue
            cycle[idx] = _loess_smooth(idx.astype(float), detrended[idx], seasonal_window)
        low = _loess_smooth(x, cycle, low_window)
        seasonal = cycle - low
        deseasonalized = y - seasonal
        trend = _loess_smooth(x, deseasonalized, trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._check_loaded()

        store = self.store_df.copy()
        store["store_key"] = _normalize_key(store["store_key"])
        store["store_id"] = _normalize_key(store["store_id"])
        store["brand_name"] = store["brand_name"].apply(
            lambda v: DEFAULT_BRAND_NAME if _is_blank(v) else v
        )
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        mask = (store["a_value_type"] == HIGH_VALUE_LABEL) & store[
            "private_domain_type"
        ].isin(RELEVANT_PRIVATE_DOMAIN_TYPES)
        store = store.loc[
            mask,
            [
                "store_key",
                "store_id",
                "brand_name",
                "org_path",
                "private_domain_type",
                "opening_date",
                "a_value_type",
            ],
        ].drop_duplicates(subset=["store_key"])

        if store.empty:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)

        sales = self.sales_df.copy()
        sales["store_key"] = _normalize_key(sales["store_key"])
        sales["biz_id"] = _normalize_key(sales["biz_id"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["trans_date", "amount"])

        merged = sales.merge(store, on="store_key", how="inner")
        merged = merged[
            (merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])
        ]

        wh = self.warehouse_df[["biz_id", "git_repo"]].copy()
        wh["biz_id"] = _normalize_key(wh["biz_id"])
        wh = wh.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(wh, on="biz_id", how="left")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record
        # (first row after sorting by trans_date descending).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return merged[INTEGRATED_COLUMNS].reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days to now), frequency and monetary (monthly averages)."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        now = pd.Timestamp(datetime.now())
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"])

        g = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        span_months = ((g["last_date"] - g["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - g["last_date"]).dt.days.clip(lower=0).astype(int)
        frequency = g["txn_count"].astype(float) / span_months
        monetary = g["total_amount"].astype(float) / span_months

        return pd.DataFrame(
            {
                "store_id": g["store_id"].values,
                "recency": recency.values,
                "frequency": frequency.values,
                "monetary": monetary.values,
            },
            columns=cols,
        )

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount."""
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"])
        d["month"] = d["trans_date"].dt.to_period("M").dt.to_timestamp()

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.groupby("month")["amount"].sum().sort_index()
            full_idx = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            series = monthly.reindex(full_idx).fillna(0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(series)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from RFM monetary level and STL trend."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan

        monetary = base["monetary"].astype(float)
        trend = base["trend"].astype(float)
        safe_monetary = monetary.where(monetary > 0, np.nan)
        ratio = (trend / safe_monetary).fillna(1.0)

        tags = np.select(
            [ratio >= TREND_GROWTH_RATIO, ratio < TREND_DECLINE_RATIO],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags}, columns=cols)

    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into 1-3 tiers and assign one of 8 segment types."""
        cols = ["store_id", "recency", "frequency", "monetary", "R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        df = rfm_df.copy()
        rec = df["recency"].astype(float)
        freq = df["frequency"].astype(float)
        mon = df["monetary"].astype(float)
        t = RFM_THRESHOLDS

        df["R_score"] = np.select(
            [rec <= t["recency"]["high"], rec <= t["recency"]["mid"]],
            [3, 2],
            default=1,
        )
        df["F_score"] = np.select(
            [freq >= t["frequency"]["high"], freq >= t["frequency"]["mid"]],
            [3, 2],
            default=1,
        )
        df["M_score"] = np.select(
            [mon >= t["monetary"]["high"], mon >= t["monetary"]["mid"]],
            [3, 2],
            default=1,
        )

        segments = [
            SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(df["R_score"].tolist(), df["F_score"].tolist(), df["M_score"].tolist())
        ]
        df["segment"] = segments
        return df[cols].reset_index(drop=True)

    def process_all(self):
        """Run the whole pipeline; returns one row per joined transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(
            rfm[["store_id", "recency", "frequency", "monetary"]], on="store_id", how="left"
        )
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        warehouse = result["git_repo"].apply(
            lambda v: "unknown-warehouse" if _is_blank(v) else str(v)
        )
        biz = result["biz_id"].apply(lambda v: "unknown-biz" if _is_blank(v) else str(v))
        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + warehouse
            + "/stores?store_id="
            + result["store_id"].astype(str)
            + "&store_key="
            + result["store_key"].astype(str)
            + "&biz_id="
            + biz
            + "&trans_date="
            + dates
        )

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
