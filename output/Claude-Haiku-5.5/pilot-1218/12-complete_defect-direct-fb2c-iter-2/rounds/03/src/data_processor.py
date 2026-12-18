"""Data integration, cleansing, RFM analytics and STL-based value tagging."""

from datetime import datetime
from urllib.parse import quote, urlencode

import math

import numpy as np
import pandas as pd


# Configurable RFM thresholds.
# recency_days: (high_limit, mid_limit) -> R=3 if recency <= high_limit, R=2 if <= mid_limit, else R=1
# frequency / monetary: (high_limit, mid_limit) -> score 3 if >= high_limit, 2 if >= mid_limit, else 1
DEFAULT_RFM_THRESHOLDS = {
    "recency_days": (90, 180),
    "frequency": (1.0, 0.5),
    "monetary": (3000.0, 1000.0),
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

VALUE_TAG_THRESHOLD = 0.05
DETAIL_LINK_BASE = "https://retail-ops.example.com/high-value-stores"


def _next_odd(x):
    x = int(x)
    if x % 2 == 0:
        x += 1
    return max(x, 3)


def _moving_average(a, w):
    w = int(w)
    return np.convolve(a, np.ones(w) / w, mode="valid")


def _loess(x, y, xout, win):
    """Local linear tricube-weighted regression evaluated at xout."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    xout = np.asarray(xout, dtype=float)
    n = len(x)
    if n == 1:
        return np.full(len(xout), float(y[0]))
    k = int(max(2, min(int(win), n)))
    out = np.empty(len(xout), dtype=float)
    for i, x0 in enumerate(xout):
        d = np.abs(x - x0)
        h = np.partition(d, k - 1)[k - 1] + 1e-12
        r = d / h
        w = np.where(r < 1.0, (1.0 - r ** 3) ** 3, 0.0)
        sw = w.sum()
        if sw <= 0:
            out[i] = y[int(np.argmin(d))]
            continue
        mx = (w * x).sum() / sw
        my = (w * y).sum() / sw
        dx = x - mx
        sxx = (w * dx * dx).sum()
        sxy = (w * dx * (y - my)).sum()
        if sxx < 1e-12:
            out[i] = my
        else:
            out[i] = my + (sxy / sxx) * (x0 - mx)
    return out


def _stl(y, period, seasonal_win=7, inner=2):
    """Simplified STL decomposition (LOESS-based) returning (trend, seasonal)."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    p = int(period)
    trend_win = _next_odd(math.ceil(1.5 * p / (1 - 1.5 / seasonal_win)))
    trend_win = min(max(trend_win, 3), n)
    t_idx = np.arange(n, dtype=float)
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner):
        detrended = y - trend
        ext = np.zeros(n + 2 * p)
        for k in range(p):
            idx = np.arange(k, n, p)
            m = len(idx)
            sub = detrended[idx]
            pred = _loess(
                np.arange(m, dtype=float),
                sub,
                np.arange(-1, m + 1, dtype=float),
                min(seasonal_win, m),
            )
            pos = np.arange(k, n + 2 * p, p)[: m + 2]
            ext[pos] = pred
        low = _moving_average(ext, p)
        low = _moving_average(low, p)
        low = _moving_average(low, 3)
        seasonal = ext[p:p + n] - low
        trend = _loess(t_idx, y - seasonal, t_idx, trend_win)
    return trend, seasonal


def _decompose_series(y):
    """Return (trend, seasonal, residual) of the most recent point of series y."""
    n = len(y)
    if n >= 24:
        p = 12
    elif n >= 4:
        p = n // 2
    else:
        p = None
    if p is None or p < 2:
        trend = float(np.mean(y)) if n else 0.0
        residual = float(y[-1] - trend) if n else 0.0
        return trend, 0.0, residual
    trend_arr, seas_arr = _stl(y, p)
    resid = y - trend_arr - seas_arr
    return float(trend_arr[-1]), float(seas_arr[-1]), float(resid[-1])


def _build_detail_link(store_key, store_id, biz_id, trans_date):
    """Build a copyable, URL-encoded link to the simulated data detail page."""
    query = urlencode(
        {
            "store_key": "" if store_key is None else str(store_key),
            "store_id": "" if store_id is None else str(store_id),
            "biz_id": "" if biz_id is None else str(biz_id),
            "trans_date": trans_date,
        }
    )
    return f"{DETAIL_LINK_BASE}/{quote(str(store_id), safe='')}/sales-details?{query}"


class DataProcessor:
    """Loads simulated tables, cleanses them, and computes analytics features."""

    BASE_COLUMNS = ["store_id", "trans_date", "amount"]

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = {k: tuple(v) for k, v in DEFAULT_RFM_THRESHOLDS.items()}
        if rfm_thresholds:
            for key, value in rfm_thresholds.items():
                self.rfm_thresholds[key] = tuple(value)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        self.integrated_df = None
        self.processed_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data must be loaded with load_data() before processing.")

    def data_integration(self):
        """Join the loaded tables and keep only High Value stores.

        Joins store dimension and sales detail via store_key, then links the
        result with warehouse information via biz_id. Returns all columns.
        """
        self._check_loaded()
        stores = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouse = self.warehouse_df.copy()

        # Conditional filtering: keep only High Value stores
        if "a_value_type" not in stores.columns:
            stores["a_value_type"] = None
        stores = stores[stores["a_value_type"].astype(str).str.strip() == "High Value"].copy()

        # Missing brand name handling
        if "brand_name" not in stores.columns:
            stores["brand_name"] = None
        brand = stores["brand_name"]
        empty_brand = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.where(~empty_brand, "Unknown Brand")

        if "opening_date" not in stores.columns:
            stores["opening_date"] = pd.NaT
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores.drop_duplicates(subset=["store_key"])
        if "store_id" in sales.columns and "store_id" in stores.columns:
            stores = stores.drop(columns=["store_id"])

        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        # Multi-table join: store dimension <-> sales via store_key
        joined = sales.merge(stores, on="store_key", how="inner")

        # Join warehouse information via biz_id
        wh = warehouse.drop_duplicates(subset=["biz_id"])
        joined = joined.merge(wh, on="biz_id", how="left")

        joined = joined.sort_values(["biz_id", "trans_date"], kind="mergesort")
        joined = joined.reset_index(drop=True)

        self.integrated_df = joined
        return joined.copy()

    def _cleanse(self, joined):
        """Data cleansing: NULL amounts, outliers and composite-key deduplication."""
        d = joined.dropna(subset=["amount", "trans_date"])

        # Outlier filtering: non-positive amounts and transactions before opening.
        # A missing opening date gives no evidence of an outlier, so it is not filtered.
        before_opening = d["opening_date"].notna() & (d["trans_date"] < d["opening_date"])
        d = d[(d["amount"] > 0) & ~before_opening]

        # Deduplication on biz_id + trans_date + store_id, keeping the latest record
        d = d.sort_values("trans_date", ascending=False, kind="mergesort")
        d = d.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        d = d.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return d.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def _prepare_base(self, df):
        if df is None or len(df) == 0:
            return pd.DataFrame(
                {
                    "store_id": pd.Series(dtype=object),
                    "trans_date": pd.Series(dtype="datetime64[ns]"),
                    "amount": pd.Series(dtype=float),
                }
            )
        d = df[self.BASE_COLUMNS].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])
        return d.reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        d = self._prepare_base(df)
        if d.empty:
            return pd.DataFrame(columns=cols)

        now = pd.Timestamp(datetime.now())
        agg = d.groupby("store_id").agg(
            first=("trans_date", "min"),
            last=("trans_date", "max"),
            cnt=("amount", "size"),
            total=("amount", "sum"),
        )
        months = np.maximum((agg["last"] - agg["first"]).dt.days.to_numpy(dtype=float) / 30.0, 1.0)
        recency = np.maximum((now - agg["last"]).dt.days.to_numpy(dtype=float), 0.0)

        result = pd.DataFrame(
            {
                "store_id": agg.index.to_numpy(),
                "recency": recency.astype(int),
                "frequency": agg["cnt"].to_numpy(dtype=float) / months,
                "monetary": agg["total"].to_numpy(dtype=float) / months,
            },
            columns=cols,
        )
        return result.reset_index(drop=True)

    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual (STL on monthly amounts)."""
        cols = ["store_id", "trend", "seasonal", "residual"]
        d = self._prepare_base(df)
        if d.empty:
            return pd.DataFrame(columns=cols)

        d["month"] = d["trans_date"].dt.to_period("M")
        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.groupby("month")["amount"].sum()
            full_idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_idx, fill_value=0.0).astype(float).to_numpy()
            trend, seasonal, residual = _decompose_series(series)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=cols)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from RFM monetary and STL trend."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=cols)

        decomp_part = decomp_df[["store_id", "trend"]] if decomp_df is not None and len(decomp_df) else pd.DataFrame(columns=["store_id", "trend"])
        merged = rfm_df[["store_id", "monetary"]].merge(decomp_part, on="store_id", how="left")
        trend = pd.to_numeric(merged["trend"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
        base = np.abs(pd.to_numeric(merged["monetary"], errors="coerce").to_numpy(dtype=float))
        base = np.where(base > 1e-9, base, 1e-9)
        ratio = trend / base

        tags = np.select(
            [ratio > VALUE_TAG_THRESHOLD, ratio < -VALUE_TAG_THRESHOLD],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame(
            {"store_id": merged["store_id"].to_numpy(), "value_tag": tags},
            columns=cols,
        )

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        rec = pd.to_numeric(out["recency"], errors="coerce").to_numpy(dtype=float)
        freq = pd.to_numeric(out["frequency"], errors="coerce").to_numpy(dtype=float)
        mon = pd.to_numeric(out["monetary"], errors="coerce").to_numpy(dtype=float)

        r_hi, r_mid = self.rfm_thresholds["recency_days"]
        f_hi, f_mid = self.rfm_thresholds["frequency"]
        m_hi, m_mid = self.rfm_thresholds["monetary"]

        r_score = np.where(rec <= r_hi, 3, np.where(rec <= r_mid, 2, 1))
        f_score = np.where(freq >= f_hi, 3, np.where(freq >= f_mid, 2, 1))
        m_score = np.where(mon >= m_hi, 3, np.where(mon >= m_mid, 2, 1))

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)

        segments = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = pd.Series(segments, index=out.index, dtype=object)
        return out

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline. Returns one row per transaction."""
        integrated = self.data_integration()
        cleaned = self._cleanse(integrated)
        base = cleaned[["store_id", "trans_date", "amount"]]

        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_part = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = cleaned.merge(seg_part, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        store_keys = result["store_key"].tolist() if "store_key" in result.columns else [None] * len(result)
        links = [
            _build_detail_link(sk, sid, bid, dt)
            for sk, sid, bid, dt in zip(
                store_keys,
                result["store_id"].tolist(),
                result["biz_id"].tolist(),
                date_str.tolist(),
            )
        ]
        result["detail_link"] = pd.Series(links, index=result.index, dtype=object)
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        result = result.reset_index(drop=True)

        self.processed_df = result
        return result.copy()
