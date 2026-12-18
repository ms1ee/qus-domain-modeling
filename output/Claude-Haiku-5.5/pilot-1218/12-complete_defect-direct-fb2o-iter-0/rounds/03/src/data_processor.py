"""Data cleansing, feature engineering, RFM segmentation and full pipeline."""
from datetime import datetime
from urllib.parse import quote

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_GIT_REPO = "Unknown Repo"
DETAIL_BASE_URL = "https://retail-ops.example.com/store-details"

# (R is high, F is high, M is high) -> segment name
SEGMENT_MAP = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}


def _odd_span(value, n):
    """Return an odd smoothing span not larger than n (minimum 3)."""
    span = min(int(value), int(n))
    if span % 2 == 0:
        span -= 1
    return max(span, 3)


def _loess(y, span):
    """Local linear LOESS smoother with tricube weights over index positions."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 3:
        return y.copy()
    span = _odd_span(span, n)
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        d = np.abs(x - x[i])
        h = np.sort(d)[span - 1]
        if h <= 0:
            h = 1.0
        w = np.where(d < h, (1.0 - (d / h) ** 3) ** 3, 0.0)
        sw = w.sum()
        if sw <= 0:
            out[i] = y[i]
            continue
        mx = (w * x).sum() / sw
        my = (w * y).sum() / sw
        dx = x - mx
        sxx = (w * dx * dx).sum()
        sxy = (w * dx * (y - my)).sum()
        slope = sxy / sxx if sxx > 1e-12 else 0.0
        out[i] = my + slope * (x[i] - mx)
    return out


def _moving_average(x, window):
    """Centered moving average with edge padding; output length equals input length."""
    x = np.asarray(x, dtype=float)
    if window <= 1 or len(x) == 0:
        return x.copy()
    window = min(int(window), len(x))
    pad_left = window // 2
    pad_right = window - 1 - pad_left
    padded = np.pad(x, (pad_left, pad_right), mode="edge")
    return np.convolve(padded, np.ones(window) / window, mode="valid")


def _stl(values, period):
    """Simplified STL decomposition (Loess-based) returning trend, seasonal, residual."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return np.zeros(0), np.zeros(0), np.zeros(0)
    if n < 3:
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
        return trend, seasonal, y - trend - seasonal

    p = min(int(period), n // 2)
    trend_span = _odd_span(2 * max(p, 1) + 1, n)
    trend = _loess(y, trend_span)
    seasonal = np.zeros(n)

    if p >= 2:
        for _ in range(2):
            detrended = y - trend
            cycle = np.zeros(n)
            for k in range(p):
                idx = np.arange(k, n, p)
                sub = detrended[idx]
                if len(sub) >= 3:
                    cycle[idx] = _loess(sub, _odd_span(7, len(sub)))
                else:
                    cycle[idx] = sub.mean()
            low = _moving_average(_moving_average(_moving_average(cycle, p), p), 3)
            seasonal = cycle - low
            trend = _loess(y - seasonal, trend_span)

    residual = y - trend - seasonal
    return trend, seasonal, residual


def _normalize_key(series):
    """Normalize join keys to trimmed strings so that type differences do not break joins."""
    return series.astype(str).str.strip()


class DataProcessor:
    """Loads simulated tables, cleanses and joins them, and computes analytics."""

    # Tier cut-offs on the data distribution: a score of 3 is the top third.
    TIER_LOW_CUT = 1.0 / 3.0
    TIER_HIGH_CUT = 2.0 / 3.0
    GROWTH_RECENCY_DAYS = 90
    STL_PERIOD = 12

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def data_integration(self):
        """Join the loaded tables and keep only High Value stores (all columns retained)."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data must be loaded with load_data() before integration.")

        # Store dimension: fill missing brand names, keep only High Value stores.
        store = self.store_df.copy()
        store["store_key"] = _normalize_key(store["store_key"])
        brand = store["brand_name"]
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        store.loc[blank, "brand_name"] = DEFAULT_BRAND_NAME
        value_type = store["a_value_type"].astype(str).str.strip().str.lower()
        store = store[value_type == HIGH_VALUE_TYPE.lower()]
        store = store.drop_duplicates(subset=["store_key"])
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # Link sales detail with store dimension via store_key.
        sales = self.sales_df.copy()
        sales["store_key"] = _normalize_key(sales["store_key"])
        sales["biz_id"] = _normalize_key(sales["biz_id"])
        merged = sales.merge(store, on="store_key", how="inner")

        # Link with warehouse information via biz_id.
        warehouse = self.warehouse_df.copy()
        warehouse["biz_id"] = _normalize_key(warehouse["biz_id"])
        warehouse = warehouse.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(DEFAULT_GIT_REPO)
        return merged.reset_index(drop=True)

    def _cleanse(self, df):
        """Remove NULL/abnormal amounts, pre-opening transactions, and duplicate records."""
        if df is None or df.empty:
            return df
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date"])
        data = data[data["amount"] > 0]
        data = data[data["trans_date"] >= data["opening_date"]]

        # Deduplicate on (biz_id, trans_date, store_id), keeping the latest record.
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return data.reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days to now), frequency and monetary (monthly averages)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"])

        result = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = datetime.now()
        span_days = (result["last_date"] - result["first_date"]).dt.days
        months = np.maximum(span_days.to_numpy(dtype=float) / 30.0, 1.0)

        result["recency"] = (now - result["last_date"]).dt.days.astype(float)
        result["frequency"] = result["txn_count"].to_numpy(dtype=float) / months
        result["monetary"] = result["total_amount"].to_numpy(dtype=float) / months
        return result[columns].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL decomposition of each store's monthly average amount; last component values."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"])

        records = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .mean()
            )
            monthly = monthly.interpolate(limit_direction="both")
            values = monthly.to_numpy(dtype=float)
            if len(values) == 0 or np.isnan(values).all():
                records.append((store_id, 0.0, 0.0, 0.0))
                continue
            values = np.where(np.isnan(values), np.nanmean(values), values)
            trend, seasonal, residual = _stl(values, self.STL_PERIOD)
            records.append(
                (
                    store_id,
                    float(trend[-1]),
                    float(seasonal[-1]),
                    float(residual[-1]),
                )
            )
        return pd.DataFrame(records, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from RFM metrics and STL trend."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "recency", "frequency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            merged = merged.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            merged["trend"] = np.nan

        trend_median = merged["trend"].median()
        if pd.isna(trend_median):
            trend_median = 0.0
        merged["trend"] = merged["trend"].fillna(trend_median)
        monetary_median = merged["monetary"].median()

        growth = (merged["trend"] > trend_median) & (
            merged["recency"] <= self.GROWTH_RECENCY_DAYS
        )
        potential = merged["monetary"] < monetary_median
        tags = np.select(
            [growth, potential],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame(
            {"store_id": merged["store_id"].to_numpy(), "value_tag": tags}
        )

    def _tier_scores(self, percentiles):
        """Map percentile ranks (0-1] to tiers 1-3 (3 = top third)."""
        return np.select(
            [percentiles > self.TIER_HIGH_CUT, percentiles > self.TIER_LOW_CUT],
            [3, 2],
            default=1,
        ).astype(int)

    def rfm_segmentation(self, rfm_df):
        """Score R/F/M in tiers 1-3 (3 best) and assign one of 8 segment types."""
        result = rfm_df.copy().reset_index(drop=True)
        if result.empty:
            result["R_score"] = pd.Series(dtype=int)
            result["F_score"] = pd.Series(dtype=int)
            result["M_score"] = pd.Series(dtype=int)
            result["segment"] = pd.Series(dtype=object)
            return result

        # Recency: fewer days since last transaction is better.
        r_pct = result["recency"].astype(float).rank(
            pct=True, method="average", ascending=False
        ).to_numpy()
        f_pct = result["frequency"].astype(float).rank(
            pct=True, method="average"
        ).to_numpy()
        m_pct = result["monetary"].astype(float).rank(
            pct=True, method="average"
        ).to_numpy()

        r_score = self._tier_scores(r_pct)
        f_score = self._tier_scores(f_pct)
        m_score = self._tier_scores(m_pct)

        segments = [
            SEGMENT_MAP[(int(r == 3), int(f == 3), int(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]

        result["R_score"] = r_score
        result["F_score"] = f_score
        result["M_score"] = m_score
        result["segment"] = np.array(segments, dtype=object)
        return result

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        joined = self.data_integration()
        df = self._cleanse(joined)
        extra_cols = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
        if df is None or df.empty:
            return pd.DataFrame(columns=list(joined.columns) + extra_cols)

        metric_src = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_src)
        decomp = self.time_series_decomposition(metric_src)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(rfm, on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"{DETAIL_BASE_URL}?store_key={quote(str(key), safe='')}"
            f"&store_id={quote(str(sid), safe='')}"
            f"&biz_id={quote(str(bid), safe='')}"
            f"&trans_date={d}"
            for key, sid, bid, d in zip(
                result["store_key"], result["store_id"], result["biz_id"], date_str
            )
        ]
        return result.reset_index(drop=True)
