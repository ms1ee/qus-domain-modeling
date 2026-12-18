"""Data cleansing, feature engineering, RFM segmentation and STL decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
DEFAULT_REPO = "UNKNOWN_REPO"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# Configurable RFM industry thresholds.
# Recency is in weeks (lower is better); frequency is average monthly
# transactions; monetary is average monthly transaction amount.
RFM_THRESHOLDS = {
    "recency_weeks": {"high": 4.0, "medium": 12.0},
    "frequency_monthly": {"high": 1.0, "medium": 0.5},
    "monetary_monthly": {"high": 3000.0, "medium": 1000.0},
}

# (R high, F high, M high) -> segment name (standard RFM 8-segment table)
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
SEGMENT_NAMES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

INTEGRATED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "biz_id", "trans_date", "amount", "git_repo",
]
RESULT_COLUMNS = INTEGRATED_COLUMNS + [
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


def _next_odd(x):
    x = int(np.ceil(x))
    return x if x % 2 == 1 else x + 1


def _loess_smooth(y, span):
    """Local weighted linear regression smoother (tricube weights) over index."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 3:
        return y.copy()
    k = min(max(3, int(span)), n)
    half = k // 2
    out = np.empty(n, dtype=float)
    for i in range(n):
        start = min(max(0, i - half), n - k)
        idx = np.arange(start, start + k)
        d = np.abs(idx - i).astype(float)
        h = d.max() + 1.0
        w = (1.0 - (d / h) ** 3) ** 3
        x = (idx - i).astype(float)
        yy = y[idx]
        sw = w.sum()
        sx = (w * x).sum()
        sxx = (w * x * x).sum()
        sy = (w * yy).sum()
        sxy = (w * x * yy).sum()
        denom = sw * sxx - sx * sx
        if abs(denom) < 1e-12 or sw <= 0:
            out[i] = sy / sw if sw > 0 else yy.mean()
        else:
            out[i] = (sxx * sy - sx * sxy) / denom
    return out


def _moving_average(x, w):
    x = np.asarray(x, dtype=float)
    w = max(1, int(w))
    if w == 1:
        return x.copy()
    left = w // 2
    right = w - left - 1
    padded = np.pad(x, (left, right), mode="edge")
    return np.convolve(padded, np.ones(w) / w, mode="valid")


def _stl(y, period, seasonal_span=7, inner=2):
    """Simplified STL decomposition (Loess-based) returning trend, seasonal, residual."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    trend_span = _next_odd(1.5 * period / (1.0 - 1.5 / seasonal_span))
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner):
        detrended = y - trend
        cycle = np.zeros(n)
        for ph in range(period):
            idx = np.arange(ph, n, period)
            if idx.size:
                cycle[idx] = _loess_smooth(detrended[idx], seasonal_span)
        low = _moving_average(_moving_average(_moving_average(cycle, period), period), 3)
        seasonal = cycle - low
        trend = _loess_smooth(y - seasonal, trend_span)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.processed_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def data_integration(self):
        """Filter stores, join store/sales/warehouse, clean and deduplicate."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data must be loaded with load_data before integration")

        # Store dimension: fill missing brand, filter high-value stores.
        store = self.store_df.copy()
        brand = store["brand_name"].fillna("").astype(str).str.strip()
        store["brand_name"] = brand.where(brand != "", DEFAULT_BRAND)
        store["a_value_type"] = store["a_value_type"].astype(str).str.strip()
        store["private_domain_type"] = store["private_domain_type"].astype(str).str.strip()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[
            store["a_value_type"].isin(HIGH_VALUE_TYPES)
            & store["private_domain_type"].isin(PRIVATE_DOMAIN_TYPES)
        ]
        store = store[["store_key", "store_id", "brand_name", "org_path",
                       "private_domain_type", "a_value_type", "opening_date"]]

        # Sales detail: remove NULL amounts and abnormal values.
        sales = self.sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["trans_date"])
        sales = sales[sales["amount"] > 0]
        sales = sales.drop(columns=["store_id"], errors="ignore")
        sales = sales[["store_key", "biz_id", "trans_date", "amount"]]

        # Join store dimension and sales via store_key.
        merged = sales.merge(store, on="store_key", how="inner")
        # Remove transactions before store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Join warehouse information via biz_id.
        wh = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates("biz_id")
        merged = merged.merge(wh, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(DEFAULT_REPO)

        # Deduplicate on composite key, keeping the latest trans_date first.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        merged = merged.reset_index(drop=True)
        return merged[INTEGRATED_COLUMNS]

    def calculate_rfm_metrics(self, df):
        """Per store: recency (days to now), frequency and monetary (monthly averages)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce").astype(float)

        grp = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        grp["recency"] = (now - grp["last_date"]).dt.days.clip(lower=0).astype(int)
        months = ((grp["last_date"] - grp["first_date"]).dt.days / 30.0).clip(lower=1.0)
        grp["frequency"] = grp["txn_count"].astype(float) / months
        grp["monetary"] = grp["total_amount"].astype(float) / months
        return grp[columns].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL decomposition of the store's average monthly transaction amount.

        Months are averaged over their transaction amounts; months without
        transactions are interpolated. Returns the last trend, seasonal and
        residual values per store.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce").astype(float)

        rows = []
        for store_id, g in d.groupby("store_id"):
            series = pd.Series(
                g["amount"].to_numpy(dtype=float),
                index=pd.DatetimeIndex(g["trans_date"]),
            ).resample("MS").mean()
            series = series.interpolate(limit_direction="both").fillna(0.0)
            values = series.to_numpy(dtype=float)
            n = len(values)
            if n < 4:
                mean = float(values.mean())
                trend, seasonal = mean, 0.0
                residual = float(values[-1] - mean)
            else:
                period = min(12, n // 2)
                t, s, r = _stl(values, period)
                trend, seasonal, residual = float(t[-1]), float(s[-1]), float(r[-1])
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Value tag per store from RFM metrics and STL trend level."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        m = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        m["trend"] = m["trend"].fillna(m["monetary"])
        safe_monetary = m["monetary"].replace(0, np.nan)
        ratio = (m["trend"] / safe_monetary).fillna(0.0)

        conditions = [
            ratio >= 1.05,
            (ratio < 0.95) | (m["recency"] > 90),
        ]
        choices = ["Growth High Value", "Potential High Value"]
        m["value_tag"] = np.select(conditions, choices, default="Stable High Value")
        return m[columns].reset_index(drop=True)

    def rfm_segmentation(self, rfm_df):
        """Score R/F/M in tiers (3 = best) and assign one of 8 segment types."""
        df = rfm_df.copy()
        t = RFM_THRESHOLDS
        weeks = df["recency"].astype(float) / 7.0
        df["R_score"] = np.where(
            weeks <= t["recency_weeks"]["high"], 3,
            np.where(weeks <= t["recency_weeks"]["medium"], 2, 1),
        ).astype(int)
        freq = df["frequency"].astype(float)
        df["F_score"] = np.where(
            freq >= t["frequency_monthly"]["high"], 3,
            np.where(freq >= t["frequency_monthly"]["medium"], 2, 1),
        ).astype(int)
        mon = df["monetary"].astype(float)
        df["M_score"] = np.where(
            mon >= t["monetary_monthly"]["high"], 3,
            np.where(mon >= t["monetary_monthly"]["medium"], 2, 1),
        ).astype(int)

        keys = zip(
            (df["R_score"] == 3).tolist(),
            (df["F_score"] == 3).tolist(),
            (df["M_score"] == 3).tolist(),
        )
        df["segment"] = [SEGMENT_MAP[(bool(r), bool(f), bool(m))] for r, f, m in keys]
        return df.reset_index(drop=True)

    def segment_statistics(self, processed_df=None):
        """Store count and transaction amount contribution proportions per segment."""
        df = processed_df if processed_df is not None else self.processed_df
        columns = ["segment", "store_count", "store_count_proportion",
                   "amount", "amount_contribution_proportion"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        store_seg = df.groupby("store_id")["segment"].first()
        store_counts = store_seg.value_counts().reindex(SEGMENT_NAMES, fill_value=0)
        total_stores = store_counts.sum()

        amounts = df.groupby("segment")["amount"].sum().reindex(SEGMENT_NAMES, fill_value=0.0)
        total_amount = amounts.sum()

        out = pd.DataFrame({
            "segment": SEGMENT_NAMES,
            "store_count": store_counts.values.astype(int),
            "store_count_proportion": (store_counts.values / total_stores) if total_stores else 0.0,
            "amount": amounts.values.astype(float),
            "amount_contribution_proportion": (amounts.values / total_amount) if total_amount else 0.0,
        })
        out["store_count_proportion"] = out["store_count_proportion"].astype(float).round(4)
        out["amount_contribution_proportion"] = out["amount_contribution_proportion"].astype(float).round(4)
        return out[columns]

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integration = self.data_integration()
        self.integrated_df = integration

        if integration.empty:
            self.processed_df = pd.DataFrame(columns=RESULT_COLUMNS)
            return self.processed_df

        rfm = self.calculate_rfm_metrics(integration)
        decomp = self.time_series_decomposition(integration)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        rfm_full = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = integration.merge(rfm_full, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result[RESULT_COLUMNS].reset_index(drop=True)
        self.processed_df = result
        return result
