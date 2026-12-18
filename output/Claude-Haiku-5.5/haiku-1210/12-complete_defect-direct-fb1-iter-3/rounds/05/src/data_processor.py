"""Data processing: integration, cleansing, RFM metrics, STL-style decomposition,
value tags, RFM segmentation and the end-to-end pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd


DEFAULT_RFM_THRESHOLDS = {
    # recency in days: score 3 if <= low, 2 if <= high, else 1 (lower is better)
    "recency": (30, 90),
    # frequency in average monthly transactions: 3 if >= high, 2 if >= low, else 1
    "frequency": (0.2, 0.5),
    # monetary in average monthly amount: 3 if >= high, 2 if >= low, else 1
    "monetary": (200.0, 500.0),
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
SEGMENT_COLUMNS = ["store_id", "recency", "frequency", "monetary", "R_score", "F_score", "M_score", "segment"]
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


# ---------------------------------------------------------------------------
# Numerical helpers for a simplified STL decomposition (no statsmodels needed)
# ---------------------------------------------------------------------------

def _odd(w):
    w = int(max(3, round(w)))
    return w if w % 2 == 1 else w + 1


def _loess(y, window):
    """Local weighted linear regression smoother (tricube weights)."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 3:
        return y.copy()
    max_window = n if n % 2 == 1 else n - 1
    window = min(_odd(window), max_window)
    if window < 3:
        return y.copy()
    half = window // 2
    x = np.arange(n, dtype=float)
    out = np.empty(n)
    for i in range(n):
        lo = min(max(0, i - half), n - window)
        hi = lo + window
        xs = x[lo:hi]
        ys = y[lo:hi]
        d = np.abs(xs - i)
        dmax = d.max()
        if dmax <= 0:
            w = np.ones_like(d)
        else:
            w = (1.0 - (d / dmax) ** 3) ** 3
        dx = xs - i
        sw = w.sum()
        if sw <= 0:
            out[i] = ys.mean()
            continue
        swx = (w * dx).sum()
        swxx = (w * dx * dx).sum()
        swy = (w * ys).sum()
        swxy = (w * dx * ys).sum()
        denom = sw * swxx - swx * swx
        if abs(denom) < 1e-12:
            out[i] = swy / sw
        else:
            out[i] = (swy * swxx - swx * swxy) / denom
    return out


def _moving_average(x, window):
    window = max(1, int(window))
    return pd.Series(np.asarray(x, dtype=float)).rolling(
        window=window, center=True, min_periods=1
    ).mean().to_numpy()


def _stl_decompose(values):
    """Simplified STL: inner loop with cycle-subseries loess, low-pass filtering
    and trend loess. Returns (trend, seasonal, residual) arrays."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty.copy(), empty.copy()
    if n == 1:
        zeros = np.zeros(1)
        return y.copy(), zeros, zeros.copy()

    period = min(12, n // 2) if n >= 4 else 0
    if period == 0:
        trend = _loess(y, _odd(min(5, n)))
        seasonal = np.zeros(n)
        residual = y - trend
        return trend, seasonal, residual

    trend_window = _odd(min(n, 2 * period + 1))
    low_window = _odd(period + 1)

    trend = _loess(y, trend_window)
    seasonal = np.zeros(n)
    for _ in range(2):
        detrended = y - trend
        cycle = np.empty(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            sub = detrended[idx]
            if len(sub) >= 3:
                cycle[idx] = _loess(sub, 7)
            else:
                cycle[idx] = sub.mean()
        low = _moving_average(cycle, period)
        low = _moving_average(low, 3)
        low = _loess(low, low_window)
        seasonal = cycle - low
        trend = _loess(y - seasonal, trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Loads simulated tables and runs the cleansing, feature engineering,
    RFM segmentation pipeline."""

    GROWTH_RATIO = 1.05
    STABLE_RATIO = 0.95
    UNKNOWN_BRAND = "Unknown Brand"
    LINK_BASE = "https://retail-ops.local/store-detail"

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = dict(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def data_integration(self):
        """Cleanse, filter, join and deduplicate the loaded tables."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data must be loaded with load_data() before integration.")

        # Store dimension: fill missing brand names, keep High Value stores.
        store = self.store_df.copy()
        brand = store["brand_name"].astype("object")
        empty_mask = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.where(~empty_mask, self.UNKNOWN_BRAND)
        store = store[store["a_value_type"] == "High Value"].copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # Sales detail: remove NULL amounts, non-positive amounts, invalid dates.
        sales = self.sales_df.copy()
        if "store_id" in sales.columns:
            sales = sales.drop(columns=["store_id"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[
            sales["amount"].notna()
            & sales["trans_date"].notna()
            & (sales["amount"] > 0)
        ]

        # Join sales with stores via store_key.
        joined = sales.merge(store, on="store_key", how="inner")

        # Outlier: transactions earlier than the store opening date.
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Join sales detail with warehouse information via biz_id.
        wh = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        joined = joined.merge(wh, on="biz_id", how="inner")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest
        # record (first row after sorting trans_date descending).
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        joined = joined.sort_values(["store_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return joined

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    @staticmethod
    def _clean_sales(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        data = self._clean_sales(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (agg["last_date"] - agg["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0)

        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0)
        agg["frequency"] = agg["tx_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[RFM_COLUMNS].reset_index(drop=True)

    def time_series_decomposition(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = self._clean_sales(df)
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        rows = []
        for store_id, grp in data.groupby("store_id"):
            series = grp.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").sum()
            values = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(values)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]) if len(trend) else 0.0,
                    "seasonal": float(seasonal[-1]) if len(seasonal) else 0.0,
                    "residual": float(residual[-1]) if len(residual) else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        trend_map = {}
        if decomp_df is not None and not decomp_df.empty:
            trend_map = dict(zip(decomp_df["store_id"], decomp_df["trend"]))

        store_ids = rfm_df["store_id"].reset_index(drop=True)
        monetary = rfm_df["monetary"].astype(float).reset_index(drop=True)
        trend = pd.Series(store_ids.map(trend_map).astype(float).to_numpy())
        trend = trend.fillna(monetary)

        safe_monetary = monetary.where(monetary > 0)
        ratio = (trend / safe_monetary).fillna(1.0)

        tags = np.select(
            [ratio >= self.GROWTH_RATIO, ratio >= self.STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": store_ids.to_numpy(), "value_tag": tags}, columns=TAG_COLUMNS)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def _score(self, values, dim, lower_better=False):
        low, high = self.rfm_thresholds[dim]
        v = np.asarray(values, dtype=float)
        if lower_better:
            s = np.where(v <= low, 3, np.where(v <= high, 2, 1))
        else:
            s = np.where(v >= high, 3, np.where(v >= low, 2, 1))
        return s.astype(int)

    def rfm_segmentation(self, rfm_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=SEGMENT_COLUMNS)

        out = rfm_df.copy().reset_index(drop=True)
        r = self._score(out["recency"], "recency", lower_better=True)
        f = self._score(out["frequency"], "frequency")
        m = self._score(out["monetary"], "monetary")
        out["R_score"] = r
        out["F_score"] = f
        out["M_score"] = m
        out["segment"] = [
            SEGMENT_MAP[(bool(rs == 3), bool(fs == 3), bool(ms == 3))]
            for rs, fs, ms in zip(r, f, m)
        ]
        return out

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metric_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[["store_id", "recency", "frequency", "monetary", "segment"]]

        result = df.merge(seg, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"]).astype("datetime64[ns]")
        result["amount"] = result["amount"].astype(float)
        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            self.LINK_BASE
            + "/" + result["store_id"].astype(str)
            + "/" + result["biz_id"].astype(str)
            + "?trans_date=" + dates
        )
        return result.reset_index(drop=True)
