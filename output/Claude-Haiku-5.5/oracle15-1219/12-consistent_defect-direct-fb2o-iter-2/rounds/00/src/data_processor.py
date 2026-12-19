"""Data integration, cleansing, feature engineering, RFM segmentation and STL analytics."""

import math
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High Value", "High")
PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
STL_PERIOD = 12

SEGMENT_TYPES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

# Keys: (R is high, F is high, M is high)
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

# Configurable industry thresholds: (high_cutoff, medium_cutoff)
# recency: days since last transaction, lower is better (<= high -> 3, <= medium -> 2, else 1)
# frequency: average monthly transactions (>= high -> 3, >= medium -> 2, else 1)
# monetary: average monthly transaction amount (>= high -> 3, >= medium -> 2, else 1)
RFM_THRESHOLDS = {
    "recency": (30, 90),
    "frequency": (4, 2),
    "monetary": (5000, 1000),
}

VALUE_TAGS = ("Growth High Value", "Stable High Value", "Potential High Value")


def _odd(value):
    value = int(math.ceil(value))
    return value if value % 2 == 1 else value + 1


def _loess(x, y, x_eval, window):
    """Tricube-weighted local linear regression evaluated at x_eval."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    x_eval = np.asarray(x_eval, dtype=float)
    n = len(x)
    window = max(1, min(int(window), n))
    out = np.empty(len(x_eval), dtype=float)
    for i, xe in enumerate(x_eval):
        d = np.abs(x - xe)
        h = np.sort(d)[window - 1]
        if h <= 0:
            h = 1.0
        u = np.clip(d / h, 0.0, 1.0)
        w = (1.0 - u ** 3) ** 3
        total_w = w.sum()
        if total_w <= 0:
            out[i] = y[int(np.argmin(d))]
            continue
        mx = (w * x).sum() / total_w
        my = (w * y).sum() / total_w
        sxx = (w * (x - mx) ** 2).sum()
        sxy = (w * (x - mx) * (y - my)).sum()
        slope = sxy / sxx if sxx > 1e-12 else 0.0
        out[i] = my + slope * (xe - mx)
    return out


def _moving_average(x, width):
    """Centered moving average that keeps the input length (edge padded)."""
    x = np.asarray(x, dtype=float)
    if width <= 1:
        return x.copy()
    left = width // 2
    right = width - 1 - left
    padded = np.pad(x, (left, right), mode="edge")
    return np.convolve(padded, np.ones(width) / width, mode="valid")


def stl_decompose(values, period=STL_PERIOD):
    """Simplified STL (Cleveland et al. 1990) decomposition using numpy only.

    Returns (trend, seasonal, residual) as numpy arrays of the input length.
    Short series fall back to a LOESS trend without seasonality.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty.copy(), empty.copy()
    if n < 3:
        return y.copy(), np.zeros(n), np.zeros(n)

    idx_all = np.arange(n, dtype=float)
    if n < 2 * period:
        window = _odd(max(3, n // 2))
        trend = _loess(idx_all, y, idx_all, window)
        return trend, np.zeros(n), y - trend

    seasonal_window = 7
    trend_window = _odd(math.ceil(1.5 * period / (1 - 1.5 / seasonal_window)))
    trend = np.zeros(n)
    seasonal = np.zeros(n)

    for _ in range(2):  # inner loop iterations
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            m = len(idx)
            if m == 0:
                continue
            sub = detrended[idx]
            cycle[idx] = _loess(np.arange(m, dtype=float), sub,
                                np.arange(m, dtype=float),
                                min(seasonal_window, m))
        low = _moving_average(cycle, period)
        low = _moving_average(low, period)
        low = _moving_average(low, 3)
        seasonal = cycle - low
        deseasonalized = y - seasonal
        trend = _loess(idx_all, deseasonalized, idx_all, trend_window)

    residual = y - trend - seasonal
    return trend, seasonal, residual


def compute_segment_statistics(df):
    """Store count proportion and transaction amount contribution per segment type."""
    columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
    if df is None or df.empty:
        return pd.DataFrame(columns=columns)

    stores = df.drop_duplicates("store_id")[["store_id", "segment"]]
    store_count = stores.groupby("segment")["store_id"].nunique()
    amount_total = df.groupby("segment")["amount"].sum()
    table = pd.DataFrame({"store_count": store_count, "amount_total": amount_total}).fillna(0.0)
    table = table.reindex(SEGMENT_TYPES, fill_value=0.0)

    total_stores = table["store_count"].sum()
    total_amount = table["amount_total"].sum()
    table["store_ratio"] = table["store_count"] / total_stores if total_stores > 0 else 0.0
    table["amount_ratio"] = table["amount_total"] / total_amount if total_amount > 0 else 0.0
    table.index.name = "segment"
    return table.reset_index()[columns]


class DataProcessor:
    """Integrates, cleans and analyzes high-value store sales data."""

    RFM_THRESHOLDS = RFM_THRESHOLDS

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        if "opening_date" in self.store_df.columns:
            self.store_df["opening_date"] = pd.to_datetime(self.store_df["opening_date"], errors="coerce")
        self.sales_df["trans_date"] = pd.to_datetime(self.sales_df["trans_date"], errors="coerce")
        self.sales_df["amount"] = pd.to_numeric(self.sales_df["amount"], errors="coerce")

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Filter high-value stores, join store -> sales (store_key) -> warehouse (biz_id)."""
        self._check_loaded()
        stores = self.store_df
        mask = stores["a_value_type"].isin(HIGH_VALUE_TYPES) & \
            stores["private_domain_type"].isin(PRIVATE_DOMAIN_TYPES)
        stores = stores[mask]
        joined = stores.merge(self.sales_df, on="store_key", how="inner")
        joined = joined.merge(self.warehouse_df, on="biz_id", how="inner")
        return joined.reset_index(drop=True)

    def _cleanse(self, df):
        """Fill missing brands, drop NULL amounts, remove outliers and deduplicate."""
        if df.empty:
            return df.copy()
        df = df.copy()
        df["brand_name"] = df["brand_name"].fillna(DEFAULT_BRAND)
        df["brand_name"] = df["brand_name"].replace("", DEFAULT_BRAND)
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        df["trans_date"] = pd.to_datetime(df["trans_date"], errors="coerce")
        df = df.dropna(subset=["amount", "trans_date", "opening_date"])
        df = df[(df["amount"] > 0) & (df["trans_date"] >= df["opening_date"])]
        # Keep the latest record per composite key: sort by trans_date descending, keep first.
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return df.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency and monetary (monthly averages)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0)
        recency = (now - grouped["last_date"]).dt.days

        return pd.DataFrame({
            "store_id": grouped["store_id"].values,
            "recency": recency.astype(int).values,
            "frequency": (grouped["txn_count"] / months).values,
            "monetary": (grouped["total_amount"] / months).values,
        }, columns=columns)

    def time_series_decomposition(self, df):
        """STL decomposition of monthly transaction amounts per store.

        Output per store: trend (net change of the trend component over the
        observed period), seasonal (latest seasonal value), residual (latest
        residual value).
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            series = group.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").sum()
            trend, seasonal, residual = stl_decompose(monthly.to_numpy(dtype=float), STL_PERIOD)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1] - trend[0]) if len(trend) > 0 else 0.0,
                "seasonal": float(seasonal[-1]) if len(seasonal) > 0 else 0.0,
                "residual": float(residual[-1]) if len(residual) > 0 else 0.0,
            })
        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM metrics and STL trend into value_tag per store."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "frequency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty and "trend" in decomp_df.columns:
            trend_part = decomp_df[["store_id", "trend"]]
        else:
            trend_part = pd.DataFrame({"store_id": base["store_id"], "trend": 0.0})
        merged = base.merge(trend_part, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(0.0)

        freq_median = merged["frequency"].median()
        tol = (merged["monetary"].abs() * 0.05).clip(lower=1e-9)

        tags = []
        for trend, freq, tolerance in zip(merged["trend"], merged["frequency"], tol):
            if trend > tolerance:
                tags.append("Growth High Value")
            elif trend < -tolerance and freq >= freq_median:
                tags.append("Potential High Value")
            else:
                tags.append("Stable High Value")

        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags},
                            columns=columns)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        r_hi, r_mid = self.RFM_THRESHOLDS["recency"]
        f_hi, f_mid = self.RFM_THRESHOLDS["frequency"]
        m_hi, m_mid = self.RFM_THRESHOLDS["monetary"]

        out["R_score"] = np.select([out["recency"] <= r_hi, out["recency"] <= r_mid],
                                   [3, 2], default=1).astype(int)
        out["F_score"] = np.select([out["frequency"] >= f_hi, out["frequency"] >= f_mid],
                                   [3, 2], default=1).astype(int)
        out["M_score"] = np.select([out["monetary"] >= m_hi, out["monetary"] >= m_mid],
                                   [3, 2], default=1).astype(int)

        out["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    def process_all(self):
        """Run the whole pipeline; returns one row per cleansed transaction."""
        self._check_loaded()
        joined = self.data_integration()
        cleaned = self._cleanse(joined)
        extra = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
        if cleaned.empty:
            return pd.DataFrame(columns=list(joined.columns) + extra)

        sales_view = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(sales_view)
        decomp = self.time_series_decomposition(sales_view)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_level = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left")
        result = cleaned.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        return result
