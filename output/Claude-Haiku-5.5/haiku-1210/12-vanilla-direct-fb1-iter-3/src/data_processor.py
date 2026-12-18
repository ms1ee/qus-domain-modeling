"""Data cleansing, feature engineering, RFM segmentation and value tagging."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_LABEL = "High Value"
PRIVATE_DOMAIN_FILTER = ["Headquarters Direct", "Regional Focus"]
DEFAULT_BRAND = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
STL_PERIOD = 12
SEASONAL_SMOOTH_WINDOW = 7

# Industry-style configurable thresholds.
# recency: days; score 3 if <= high, 2 if <= medium, else 1.
# frequency / monetary: score 3 if >= high, 2 if >= medium, else 1.
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 30, "medium": 90},
    "frequency": {"high": 4, "medium": 2},
    "monetary": {"high": 5000, "medium": 1500},
}

# Keys are (R is high, F is high, M is high); high means score 3.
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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_COLUMNS = ["store_id", "recency", "frequency", "monetary", "R_score", "F_score", "M_score", "segment"]
PROCESS_COLUMNS = [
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


def _loess(x, y, window):
    """Local linear (tricube-weighted) smoother evaluated at every x."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    n = len(x)
    if n == 0:
        return np.zeros(0)
    if n == 1 or window <= 1:
        return y.copy()
    k = min(int(window), n)
    out = np.zeros(n)
    for i in range(n):
        d = x - x[i]
        dist = np.abs(d)
        order = np.argsort(dist, kind="mergesort")[:k]
        h = dist[order[-1]] + 1e-9
        w = (1.0 - (dist[order] / h) ** 3) ** 3
        dd = d[order]
        yy = y[order]
        s0 = w.sum()
        if s0 <= 0:
            out[i] = y[i]
            continue
        s1 = (w * dd).sum()
        s2 = (w * dd * dd).sum()
        t0 = (w * yy).sum()
        t1 = (w * dd * yy).sum()
        denom = s0 * s2 - s1 * s1
        if s2 > 0 and denom > 1e-10 * s0 * s2:
            out[i] = (s2 * t0 - s1 * t1) / denom
        else:
            out[i] = t0 / s0
    return out


def _stl_decompose(values, period=STL_PERIOD):
    """Simplified STL decomposition (loess-based) returning trend, seasonal, residual."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty, empty
    if n == 1:
        return y.copy(), np.zeros(1), np.zeros(1)
    x = np.arange(n, dtype=float)
    if n < 2 * period:
        # Not enough data for a seasonal component: loess trend only.
        trend = _loess(x, y, window=n)
        seasonal = np.zeros(n)
        return trend, seasonal, y - trend - seasonal

    trend_window = min(n, max(3, 2 * period + 1))
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(2):
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            if len(idx) == 0:
                continue
            cycle[idx] = _loess(
                idx.astype(float),
                detrended[idx],
                window=min(len(idx), SEASONAL_SMOOTH_WINDOW),
            )
        low = pd.Series(cycle).rolling(period, center=True, min_periods=1).mean()
        low = low.rolling(period, center=True, min_periods=1).mean()
        low = low.rolling(3, center=True, min_periods=1).mean().to_numpy()
        seasonal = cycle - low
        trend = _loess(x, y - seasonal, window=trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the cleansing, analysis and segmentation pipeline on loaded tables."""

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = {
            dim: dict(vals) for dim, vals in DEFAULT_RFM_THRESHOLDS.items()
        }
        if rfm_thresholds:
            for dim, vals in rfm_thresholds.items():
                if dim in self.rfm_thresholds:
                    self.rfm_thresholds[dim].update(vals)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.integrated_df = None

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # ---------------------------------------------------------------- cleansing
    def _clean_stores(self):
        stores = self.store_df.copy()
        brand = stores["brand_name"].astype(object)
        brand = brand.where(brand.notna(), np.nan)
        brand = brand.replace(r"^\s*$", np.nan, regex=True)
        stores["brand_name"] = brand.fillna(DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        mask = (
            stores["a_value_type"].astype(str).str.strip() == HIGH_VALUE_LABEL
        ) & stores["private_domain_type"].astype(str).str.strip().isin(PRIVATE_DOMAIN_FILTER)
        return stores[mask].copy()

    def _clean_sales(self):
        sales = self.sales_df.copy()
        sales = sales.dropna(subset=["amount"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["trans_date"])
        sales = sales[sales["amount"] > 0]
        return sales.copy()

    def _deduplicate(self, df):
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        return df.sort_index(kind="mergesort")

    # -------------------------------------------------------------- integration
    def data_integration(self):
        """Join, filter and cleanse the loaded tables; returns the joined rows."""
        self._require_loaded()
        stores = self._clean_stores()
        sales = self._clean_sales()
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")

        merged = sales.merge(stores, on="store_key", how="inner")
        # Outlier: transactions earlier than the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]
        merged = merged.merge(warehouse, on="biz_id", how="inner")
        merged = self._deduplicate(merged)
        merged = merged.reset_index(drop=True)
        self.integrated_df = merged
        return merged.copy()

    # ----------------------------------------------------------------- features
    def calculate_rfm_metrics(self, df):
        """One row per store: recency (days), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days.astype(float)
        months = np.maximum(span_days / 30.0, 1.0)

        now = pd.Timestamp(datetime.now()).normalize()
        recency = (now - grouped["last_date"].dt.normalize()).dt.days.astype(float)
        recency = recency.clip(lower=0.0)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"].to_numpy(),
                "recency": recency.to_numpy(dtype=float),
                "frequency": (grouped["txn_count"].to_numpy(dtype=float) / months.to_numpy()),
                "monetary": (grouped["total_amount"].to_numpy(dtype=float) / months.to_numpy()),
            }
        )
        return result[RFM_COLUMNS]

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.

        Returns one row per store with the latest trend, seasonal and residual values.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = data.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            s = series.droplevel(0).sort_index()
            full_index = pd.date_range(s.index.min(), s.index.max(), freq="MS")
            s = s.reindex(full_index, fill_value=0.0)
            values = s.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(values, STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM metrics and STL trend into a value_tag per store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)
        base = rfm_df[["store_id", "recency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
            base = base.merge(trend_df, on="store_id", how="left")
        else:
            base["trend"] = np.nan
        trend = base["trend"].fillna(0.0).to_numpy(dtype=float)
        recency = base["recency"].to_numpy(dtype=float)
        monetary = base["monetary"].to_numpy(dtype=float)
        recent_limit = self.rfm_thresholds["recency"]["medium"]

        growth = (trend > monetary) & (recency <= recent_limit)
        stable = recency <= recent_limit
        tags = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------ segmentation
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 and assign one of 8 segment types."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=SEGMENT_COLUMNS)
        df = rfm_df.copy().reset_index(drop=True)
        t = self.rfm_thresholds
        r = df["recency"].to_numpy(dtype=float)
        f = df["frequency"].to_numpy(dtype=float)
        m = df["monetary"].to_numpy(dtype=float)

        r_score = np.select(
            [r <= t["recency"]["high"], r <= t["recency"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        f_score = np.select(
            [f >= t["frequency"]["high"], f >= t["frequency"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        m_score = np.select(
            [m >= t["monetary"]["high"], m >= t["monetary"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        df["R_score"] = r_score
        df["F_score"] = f_score
        df["M_score"] = m_score
        keys = list(
            zip(
                (r_score == 3).tolist(),
                (f_score == 3).tolist(),
                (m_score == 3).tolist(),
            )
        )
        df["segment"] = [SEGMENT_MAP[(bool(a), bool(b), bool(c))] for a, b, c in keys]
        return df[SEGMENT_COLUMNS]

    # --------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        merged = self.data_integration()
        if merged.empty:
            return pd.DataFrame(columns=PROCESS_COLUMNS)

        metrics_input = merged[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = merged.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["value_tag"] = result["value_tag"].fillna("Potential High Value")

        links = [
            f"repo://{repo}/detail?store_id={store}&date={day.strftime('%Y-%m-%d')}"
            for repo, store, day in zip(
                result["git_repo"], result["store_id"], result["trans_date"]
            )
        ]
        result["detail_link"] = links
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return result
