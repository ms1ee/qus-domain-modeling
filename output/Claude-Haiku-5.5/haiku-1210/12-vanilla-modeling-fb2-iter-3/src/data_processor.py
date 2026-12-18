"""Data integration, cleansing, feature engineering, STL decomposition and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_STL_PERIOD = 12
DEDUP_KEY = ["biz_id", "trans_date", "store_id"]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESS_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]

# Keys are (recency_high, frequency_high, monetary_high); True means score 3.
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


def _moving_average(values, window):
    """Centered moving average with edge padding; output has the same length as input."""
    x = np.asarray(values, dtype=float)
    n = x.size
    if window <= 1 or n == 0:
        return x.copy()
    pad = window // 2
    padded = np.pad(x, pad, mode="edge")
    out = np.convolve(padded, np.ones(window) / window, mode="valid")
    return out[:n]


def _loess(values, window):
    """Local linear regression smoother with tricube weights."""
    y = np.asarray(values, dtype=float)
    n = y.size
    if n == 0:
        return y.copy()
    if n < 3:
        return np.full(n, y.mean())
    k = min(max(int(window), 2), n)
    x = np.arange(n, dtype=float)
    fitted = np.empty(n)
    for i in range(n):
        dist = np.abs(x - i)
        idx = np.argsort(dist, kind="stable")[:k]
        d = dist[idx]
        dmax = d.max()
        if dmax > 0:
            u = np.clip(d / dmax, 0.0, 1.0)
            w = (1.0 - u ** 3) ** 3
        else:
            w = np.ones(k)
        sw = w.sum()
        xs = x[idx]
        ys = y[idx]
        if sw <= 1e-12:
            fitted[i] = ys.mean()
            continue
        xm = np.sum(w * xs) / sw
        ym = np.sum(w * ys) / sw
        var = np.sum(w * (xs - xm) ** 2)
        slope = np.sum(w * (xs - xm) * (ys - ym)) / var if var > 1e-12 else 0.0
        fitted[i] = ym + slope * (i - xm)
    return fitted


def _next_odd(value):
    value = int(value)
    return value if value % 2 == 1 else value + 1


def _stl(y, period=DEFAULT_STL_PERIOD, seasonal_window=7, inner_iterations=2):
    """Simplified STL decomposition (Loess-based) implemented with numpy."""
    y = np.asarray(y, dtype=float)
    n = y.size
    trend_window = _next_odd(np.ceil(1.5 * period / (1 - 1.5 / seasonal_window)))
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner_iterations):
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            if idx.size == 0:
                continue
            cycle[idx] = _loess(detrended[idx], seasonal_window)
        low = _moving_average(cycle, period)
        low = _moving_average(low, period)
        low = _moving_average(low, 3)
        seasonal = cycle - low
        trend = _loess(y - seasonal, trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full cleansing, feature engineering and segmentation pipeline."""

    def __init__(self, tier_cutoffs=(1.0 / 3.0, 2.0 / 3.0), stl_period=DEFAULT_STL_PERIOD):
        # Configurable percentile cut-offs for low/medium/high RFM tiers.
        self.tier_cutoffs = tuple(tier_cutoffs)
        self.stl_period = int(stl_period)
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        if store_df is None or sales_df is None or warehouse_df is None:
            raise ValueError("store_df, sales_df and warehouse_df must not be None.")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # --------------------------------------------------------- integration step
    def data_integration(self):
        """Join, filter and cleanse the loaded tables; returns one row per valid transaction."""
        self._require_loaded()

        # Store dimension: fill missing brand names and keep only target stores.
        store = self._store_df.copy()
        store["brand_name"] = store["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND_NAME)
        store["opening_date"] = pd.to_datetime(store["opening_date"])
        store = store[
            (store["a_value_type"].astype(str).str.strip() == HIGH_VALUE_TYPE)
            & (store["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        ]

        # Sales detail: normalize types. store_id is taken from the store dimension.
        sales = self._sales_df.copy()
        sales = sales.drop(columns=["store_id"], errors="ignore")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        # Join store dimension (store_key) and warehouse information (biz_id).
        merged = sales.merge(store, on="store_key", how="inner")
        warehouse = self._warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Missing values: remove records with NULL amount (or missing date).
        merged = merged.dropna(subset=["amount", "trans_date"])

        # Outliers: non-positive amounts and transactions before store opening.
        merged = merged[(merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])]

        # Deduplication: keep the latest record per (biz_id, trans_date, store_id).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEY, keep="first")

        merged = merged.sort_values(["store_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return merged

    # ------------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """Per store: recency (days since last trade), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce").fillna(0.0)

        now = pd.Timestamp(datetime.now())
        grouped = d.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        result = pd.DataFrame({
            "store_id": grouped["store_id"].values,
            "recency": (now - grouped["last_date"]).dt.days.astype(int).values,
            "frequency": (grouped["txn_count"] / months).astype(float).values,
            "monetary": (grouped["total_amount"] / months).astype(float).values,
        })
        return result[RFM_COLUMNS]

    # ------------------------------------------------------- STL decomposition
    def _decompose_series(self, y):
        period = self.stl_period
        if y.size >= 2 * period:
            return _stl(y, period)
        window = 3 if y.size >= 3 else 1
        trend = _moving_average(y, window)
        return trend, np.zeros_like(y), y - trend

    def time_series_decomposition(self, df):
        """STL decomposition of each store's monthly transaction amount (latest component values)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce").fillna(0.0)
        d["month"] = d["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = d.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            series = series.droplevel(0)
            idx = pd.date_range(series.index.min(), series.index.max(), freq="MS")
            y = series.reindex(idx, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._decompose_series(y)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store with a high-value attribute tag from RFM metrics and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        decomp = decomp_df if decomp_df is not None else pd.DataFrame(columns=DECOMP_COLUMNS)
        base = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp[["store_id", "trend"]], on="store_id", how="left"
        )
        base["trend"] = base["trend"].fillna(base["monetary"])
        recency_median = base["recency"].median()

        growing = base["trend"] >= base["monetary"]
        recent = base["recency"] <= recency_median
        tags = np.where(
            growing,
            "Growth High Value",
            np.where(recent, "Stable High Value", "Potential High Value"),
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    # ----------------------------------------------------------- segmentation
    def _tier_score(self, series, higher_is_better):
        """Score 1-3 by percentile rank (3 = best tier)."""
        pct = series.astype(float).rank(method="average", pct=True, ascending=higher_is_better)
        low, high = self.tier_cutoffs
        scores = np.where(pct > high, 3, np.where(pct > low, 2, 1))
        return pd.Series(scores, index=series.index, dtype=int)

    def rfm_segmentation(self, rfm_df):
        """Add R/F/M scores (1-3) and the 8-way customer segment label."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        out["R_score"] = self._tier_score(out["recency"], higher_is_better=False)
        out["F_score"] = self._tier_score(out["frequency"], higher_is_better=True)
        out["M_score"] = self._tier_score(out["monetary"], higher_is_better=True)

        keys = list(zip(
            (out["R_score"] == 3).tolist(),
            (out["F_score"] == 3).tolist(),
            (out["M_score"] == 3).tolist(),
        ))
        out["segment"] = [SEGMENT_MAP[k] for k in keys]
        return out

    # ---------------------------------------------------------- full pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction with analytics columns."""
        df = self.data_integration()
        final_columns = list(df.columns) + PROCESS_EXTRA_COLUMNS
        if df.empty:
            return pd.DataFrame(columns=final_columns)

        metrics_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        out = df.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id", how="left",
        )
        out = out.merge(tags, on="store_id", how="left")

        date_str = out["trans_date"].dt.strftime("%Y-%m-%d")
        out["detail_link"] = (
            "repo://" + out["git_repo"].astype(str)
            + "/detail?store_id=" + out["store_id"].astype(str)
            + "&date=" + date_str
        )
        return out[final_columns].reset_index(drop=True)
