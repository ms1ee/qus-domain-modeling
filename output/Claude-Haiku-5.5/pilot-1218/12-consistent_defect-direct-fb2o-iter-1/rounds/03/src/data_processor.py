"""Data integration, cleansing, feature engineering, RFM segmentation and
time-series decomposition for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


# Per PRD 2.1: retain stores with a_value_type='High' or private domain type
# 'Headquarters Direct' / 'Regional Focus'
HIGH_VALUE_TYPES = ("High",)
PRIVATE_DOMAIN_FILTER = ("Headquarters Direct", "Regional Focus")

# Configurable industry thresholds.
# recency_weeks: (score-3 upper bound, score-2 upper bound); smaller is better
# frequency / monetary: (score-3 lower bound, score-2 lower bound); larger is better
DEFAULT_RFM_THRESHOLDS = {
    "recency_weeks": (4, 12),
    "frequency": (2, 1),
    "monetary": (2000, 800),
}

# Key: (R is high, F is high, M is high) where high means score 3
SEGMENT_MAP = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General New Customer",
    (0, 0, 0): "General Development Customer",
}

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
EXTRA_OUTPUT_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


def _loess(x, y, width):
    """Local linear regression with tricube weights over a centered window."""
    n = len(y)
    half = max(width // 2, 1)
    out = np.empty(n, dtype=float)
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        xs = x[lo:hi]
        ys = y[lo:hi]
        dist = np.abs(xs - x[i])
        scale = dist.max() + 1e-9
        w = (1.0 - (dist / scale) ** 3) ** 3
        sw = w.sum()
        if sw <= 0:
            out[i] = ys.mean()
            continue
        xm = (w * xs).sum() / sw
        ym = (w * ys).sum() / sw
        denom = (w * (xs - xm) ** 2).sum()
        slope = (w * (xs - xm) * (ys - ym)).sum() / denom if denom > 1e-12 else 0.0
        out[i] = ym + slope * (x[i] - xm)
    return out


def _moving_average(v, period):
    """Centered moving average with edge padding; output has the same length as v."""
    left = period // 2
    right = period - 1 - left
    padded = np.pad(v, (left, right), mode="edge")
    return np.convolve(padded, np.ones(period) / period, mode="valid")


def _stl(y, period, outer_iter=2):
    """Simplified STL decomposition (LOESS trend + cycle-subseries seasonal)."""
    n = len(y)
    x = np.arange(n, dtype=float)
    width = max(3, period)
    if width % 2 == 0:
        width += 1
    max_width = n if n % 2 == 1 else n - 1
    width = min(width, max_width)

    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(outer_iter):
        deseason = y - seasonal
        trend = _loess(x, deseason, width)
        detrend = y - trend
        cycle = np.empty(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            cycle[idx] = detrend[idx].mean()
        low = _moving_average(cycle, period)
        seasonal = cycle - low
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _decompose_series(y):
    """Return (trend, seasonal, residual) of the latest point for a monthly series."""
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 4:
        trend = float(np.mean(y))
        return trend, 0.0, float(y[-1] - trend)
    period = 12 if n >= 24 else n // 2
    trend, seasonal, residual = _stl(y, period)
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Processes loaded store, sales and warehouse tables into analytics output."""

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = dict(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------
    # Data extraction and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join store, sales and warehouse tables and keep only the retained stores.

        Store dimension and sales detail are linked on store_key (inner join).
        A store is retained when its a_value_type is 'High' or its private domain
        type is 'Headquarters Direct' or 'Regional Focus'. The sales detail is then
        linked to the warehouse table on biz_id with a left join so that no sales
        row is lost when its business group has no warehouse record.
        """
        self._check_loaded()
        stores = self._store_df.copy()
        keep_mask = (
            stores["a_value_type"].isin(HIGH_VALUE_TYPES)
            | stores["private_domain_type"].isin(PRIVATE_DOMAIN_FILTER)
        )
        stores = stores[keep_mask]
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])

        joined = sales.merge(stores, on="store_key", how="inner")
        joined = joined.merge(self._warehouse_df, on="biz_id", how="left")
        if "git_repo" in joined.columns:
            joined["git_repo"] = joined["git_repo"].fillna("UNKNOWN")
        joined = joined.reset_index(drop=True)
        return joined

    # ------------------------------------------------------------------
    # Cleansing and deduplication
    # ------------------------------------------------------------------
    def _cleanse(self, df):
        out = df.copy()
        out["brand_name"] = out["brand_name"].replace("", np.nan).fillna("Unknown Brand")
        out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
        out = out[out["amount"].notna()]
        out = out[out["amount"] > 0]
        out["trans_date"] = pd.to_datetime(out["trans_date"])
        out["opening_date"] = pd.to_datetime(out["opening_date"])
        out = out[out["trans_date"] >= out["opening_date"]]

        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (per month), monetary (per month)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"])

        grouped = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total=("amount", "sum"),
        ).reset_index()

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = np.maximum(span_days.to_numpy(dtype=float) / 30.0, 1.0)

        now = pd.Timestamp(datetime.now())
        recency = np.maximum((now - grouped["last_date"]).dt.days.to_numpy(dtype=float), 0)

        result = pd.DataFrame({
            "store_id": grouped["store_id"].to_numpy(),
            "recency": recency.astype(int),
            "frequency": grouped["tx_count"].to_numpy(dtype=float) / months,
            "monetary": grouped["total"].to_numpy(dtype=float) / months,
        })
        return result[RFM_COLUMNS]

    def time_series_decomposition(self, df):
        """One row per store: latest STL trend, seasonal and residual of monthly amounts."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"])
        d["month"] = d["trans_date"].dt.to_period("M")

        monthly = d.groupby(["store_id", "month"])["amount"].sum().reset_index()

        rows = []
        for store_id, g in monthly.groupby("store_id"):
            series = g.set_index("month")["amount"]
            idx = pd.period_range(series.index.min(), series.index.max(), freq="M")
            y = series.reindex(idx, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _decompose_series(y)
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from RFM metrics and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        merged = rfm_df[["store_id", "frequency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]] if decomp_df is not None and not decomp_df.empty
            else pd.DataFrame({"store_id": [], "trend": []}),
            on="store_id",
            how="left",
        )
        merged["trend"] = merged["trend"].fillna(merged["monetary"])

        tags = []
        freq_mid = self.rfm_thresholds["frequency"][1]
        for trend, monetary, frequency in zip(merged["trend"], merged["monetary"], merged["frequency"]):
            if trend > 0 and trend > monetary * 1.05:
                tags.append("Growth High Value")
            elif frequency >= freq_mid:
                tags.append("Stable High Value")
            else:
                tags.append("Potential High Value")

        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy()
        th = self.rfm_thresholds
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        weeks = out["recency"].to_numpy(dtype=float) / 7.0
        r_hi, r_mid = th["recency_weeks"]
        f_hi, f_mid = th["frequency"]
        m_hi, m_mid = th["monetary"]

        r_score = np.where(weeks <= r_hi, 3, np.where(weeks <= r_mid, 2, 1))
        f_vals = out["frequency"].to_numpy(dtype=float)
        f_score = np.where(f_vals >= f_hi, 3, np.where(f_vals >= f_mid, 2, 1))
        m_vals = out["monetary"].to_numpy(dtype=float)
        m_score = np.where(m_vals >= m_hi, 3, np.where(m_vals >= m_mid, 2, 1))

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = [
            SEGMENT_MAP[(int(r == 3), int(f == 3), int(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        joined = self.data_integration()
        base_cols = list(joined.columns)
        empty_cols = base_cols + EXTRA_OUTPUT_COLUMNS

        if joined.empty:
            return pd.DataFrame(columns=empty_cols)

        cleansed = self._cleanse(joined)
        if cleansed.empty:
            return pd.DataFrame(columns=empty_cols)

        metric_input = cleansed[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = cleansed.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )

        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result[empty_cols]
