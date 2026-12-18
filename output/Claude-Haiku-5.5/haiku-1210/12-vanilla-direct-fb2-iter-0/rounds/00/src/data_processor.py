"""Data cleansing, feature engineering, RFM segmentation and value tagging.

Only pandas and numpy are used. The STL decomposition is implemented here with
a compact numpy-based LOESS / STL routine because statsmodels is not available.
"""

from datetime import datetime

import numpy as np
import pandas as pd

TARGET_VALUE_TYPE = "High Value"
TARGET_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]

# (high_threshold, mid_threshold)
#   recency : lower is better -> score 3 if <= high, 2 if <= mid, else 1
#   frequency / monetary : higher is better -> score 3 if >= high, 2 if >= mid, else 1
DEFAULT_RFM_THRESHOLDS = {
    "recency": (30, 90),
    "frequency": (2, 1),
    "monetary": (1000, 500),
}

# Segment lookup keyed by code = R_high*4 + F_high*2 + M_high
# (a dimension is "high" only when its score is 3).
SEGMENT_BY_CODE = {
    7: "High-Value Customer",               # R high, F high, M high
    3: "Important Retention Customer",      # R low,  F high, M high
    5: "Important Development Customer",    # R high, F low,  M high
    1: "Important Recovery Customer",       # R low,  F low,  M high
    6: "General Value Customer",            # R high, F high, M low
    2: "General Retained Customer",         # R low,  F high, M low
    4: "General New Customer",              # R high, F low,  M low
    0: "General Development Customer",      # R low,  F low,  M low
}

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
RFM_SEGMENT_COLUMNS = [
    "store_id", "recency", "frequency", "monetary",
    "R_score", "F_score", "M_score", "segment",
]


def _next_odd(value):
    v = int(np.ceil(value))
    return v if v % 2 == 1 else v + 1


def _loess_1d(x, y, xout, window):
    """Local linear LOESS with tricube weights, evaluated at xout."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    xout = np.asarray(xout, dtype=float)
    n = len(x)
    out = np.zeros(len(xout))
    if n == 0:
        return out
    k = int(max(1, min(window, n)))

    for j, x0 in enumerate(xout):
        d = np.abs(x - x0)
        if k < n:
            idx = np.argpartition(d, k - 1)[:k]
        else:
            idx = np.arange(n)
        dd = d[idx]
        h = dd.max()
        if h <= 0:
            w = np.ones(len(idx))
        else:
            u = dd / h
            w = np.clip((1.0 - u ** 3) ** 3, 0.0, None)

        yi = y[idx]
        sw = w.sum()
        if sw <= 0:
            out[j] = yi.mean()
            continue
        dx = x[idx] - x0
        sx = (w * dx).sum()
        sxx = (w * dx * dx).sum()
        sy = (w * yi).sum()
        sxy = (w * dx * yi).sum()
        det = sw * sxx - sx * sx
        if abs(det) < 1e-12 * max(1.0, sw * sxx):
            out[j] = sy / sw
        else:
            out[j] = (sxx * sy - sx * sxy) / det
    return out


def _stl_decompose(y, period, seasonal_window=7, inner_iterations=2):
    """Simplified STL (Seasonal-Trend decomposition using LOESS).

    Returns (trend, seasonal, residual) arrays of the same length as y.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    t = np.arange(n, dtype=float)
    trend_window = _next_odd(1.5 * period / (1.0 - 1.5 / seasonal_window))
    low_window = _next_odd(period)

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner_iterations):
        detrended = y - trend

        # Cycle-subseries smoothing.
        cycle = np.zeros(n)
        for phase in range(period):
            idx = np.arange(phase, n, period)
            if idx.size == 0:
                continue
            m = idx.size
            pos = np.arange(m, dtype=float)
            cycle[idx] = _loess_1d(pos, detrended[idx], pos, min(seasonal_window, m))

        # Low-pass filter of the cycle-subseries and seasonal extraction.
        low = _loess_1d(t, cycle, t, low_window)
        seasonal = cycle - low

        # Trend from the deseasonalized series.
        deseasonal = y - seasonal
        trend = _loess_1d(t, deseasonal, t, trend_window)

    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs cleansing, RFM analysis, STL decomposition and tagging."""

    def __init__(self, thresholds=None):
        self.thresholds = {k: tuple(v) for k, v in DEFAULT_RFM_THRESHOLDS.items()}
        if thresholds:
            for key, value in thresholds.items():
                if key not in self.thresholds:
                    raise ValueError(f"Unknown RFM threshold key: {key}")
                self.thresholds[key] = tuple(value)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        if store_df is None or sales_df is None or warehouse_df is None:
            raise ValueError("store_df, sales_df and warehouse_df must all be provided")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    # Extraction, integration and cleansing
    # ------------------------------------------------------------------
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: fill missing brand names, keep high-value stores.
        store = self.store_df.copy()
        store["brand_name"] = store["brand_name"].replace("", np.nan).fillna("Unknown Brand")
        store = store[
            (store["a_value_type"] == TARGET_VALUE_TYPE)
            & (store["private_domain_type"].isin(TARGET_DOMAIN_TYPES))
        ].copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # Sales detail: type normalisation and removal of NULL amounts.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Join store dimension with sales via store_key.
        if "store_id" in sales.columns and "store_id" in store.columns:
            store = store.drop(columns=["store_id"])
        merged = sales.merge(store, on="store_key", how="inner")

        # Join with warehouse information via biz_id.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Outlier removal: non-positive amounts or transactions before opening.
        merged = merged[
            (merged["amount"] > 0)
            & (merged["trans_date"] >= merged["opening_date"])
        ]

        # Deduplication on biz_id + trans_date + store_id, keeping the latest row.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        return merged.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Return one row per store with recency, frequency and monetary."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        grouped = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days.to_numpy(dtype=float)
        months = np.maximum(span_days / 30.0, 1.0)
        recency = (now - grouped["last_date"]).dt.days.to_numpy()

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency,
                "frequency": grouped["txn_count"].to_numpy(dtype=float) / months,
                "monetary": grouped["total_amount"].to_numpy(dtype=float) / months,
            }
        )

    # ------------------------------------------------------------------
    # STL time-series decomposition
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """Return one row per store with the latest trend, seasonal and residual.

        The per-store monthly series is the sum of transaction amounts per
        calendar month (months without transactions count as zero).
        """
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d["month"] = d["trans_date"].dt.to_period("M")
        monthly = d.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level="store_id"):
            s = series.droplevel("store_id")
            full = pd.period_range(s.index.min(), s.index.max(), freq="M")
            s = s.reindex(full, fill_value=0.0)
            y = s.to_numpy(dtype=float)
            n = len(y)

            if n >= 24:
                period = 12
            elif n >= 4:
                period = max(2, n // 2)
            else:
                period = None

            if period is None:
                trend_last = float(y.mean())
                seasonal_last = 0.0
                residual_last = float(y[-1] - trend_last)
            else:
                tr, se, re_ = _stl_decompose(y, period)
                trend_last = float(tr[-1])
                seasonal_last = float(se[-1])
                residual_last = float(re_[-1])

            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend_last,
                    "seasonal": seasonal_last,
                    "residual": residual_last,
                }
            )

        if not rows:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------
    # High-value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store with value_tag from RFM and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "recency", "monetary"]].copy().reset_index(drop=True)
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
        base["trend"] = base["trend"].fillna(0.0)

        monetary = base["monetary"].astype(float).to_numpy()
        recency = base["recency"].astype(float).to_numpy()
        trend = base["trend"].astype(float).to_numpy()

        has_value = monetary > 0
        safe_monetary = np.where(has_value, monetary, 1.0)
        ratio = trend / safe_monetary
        active = recency <= self.thresholds["recency"][1]

        growth = has_value & active & (ratio >= 1.0)
        stable = has_value & active & (ratio >= 0.5)
        tags = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Add R/F/M scores (1-3) and the 8-way customer segment."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=RFM_SEGMENT_COLUMNS)

        out = rfm_df[RFM_COLUMNS].copy().reset_index(drop=True)
        rec = out["recency"].astype(float).to_numpy()
        freq = out["frequency"].astype(float).to_numpy()
        mon = out["monetary"].astype(float).to_numpy()

        r_hi, r_mid = self.thresholds["recency"]
        f_hi, f_mid = self.thresholds["frequency"]
        m_hi, m_mid = self.thresholds["monetary"]

        out["R_score"] = np.where(rec <= r_hi, 3, np.where(rec <= r_mid, 2, 1)).astype(int)
        out["F_score"] = np.where(freq >= f_hi, 3, np.where(freq >= f_mid, 2, 1)).astype(int)
        out["M_score"] = np.where(mon >= m_hi, 3, np.where(mon >= m_mid, 2, 1)).astype(int)

        code = (
            (out["R_score"] == 3).astype(int) * 4
            + (out["F_score"] == 3).astype(int) * 2
            + (out["M_score"] == 3).astype(int)
        )
        out["segment"] = code.map(SEGMENT_BY_CODE)
        return out[RFM_SEGMENT_COLUMNS]

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        df = self.data_integration()

        base = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        result = df.copy()
        if not seg.empty:
            result = result.merge(
                seg[["store_id", "recency", "frequency", "monetary", "segment"]],
                on="store_id",
                how="left",
            )
        else:
            for col in ["recency", "frequency", "monetary", "segment"]:
                result[col] = pd.Series(dtype=object)
        if not tags.empty:
            result = result.merge(tags, on="store_id", how="left")
        else:
            result["value_tag"] = pd.Series(dtype=object)

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        if result.empty:
            result["detail_link"] = pd.Series(dtype=object)
        else:
            date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
            result["detail_link"] = (
                "repo://"
                + result["git_repo"].astype(str)
                + "/detail?store_id="
                + result["store_id"].astype(str)
                + "&date="
                + date_str
            )

        return result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
