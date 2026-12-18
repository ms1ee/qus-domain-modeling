"""Data integration, cleansing, feature engineering, RFM and STL-style decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPES = ("High", "High Value")
PRIVATE_DOMAIN_KEEP = ("Headquarters Direct", "Regional Focus")
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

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

PROCESSED_COLUMNS = [
    "biz_id", "trans_date", "store_key", "amount", "store_id", "brand_name",
    "org_path", "private_domain_type", "a_value_type", "opening_date", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


def _loess_smooth(values, window):
    """Local linear (tricube-weighted) smoother used as the STL trend estimator."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n < 3:
        return y.copy()
    w = min(window, n)
    if w % 2 == 0:
        w -= 1
    w = max(w, 3)
    half = w // 2
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, lo + w)
        lo = max(0, hi - w)
        xs = x[lo:hi]
        ys = y[lo:hi]
        dist = np.abs(xs - i)
        scale = dist.max() + 1.0
        wts = (1.0 - (dist / scale) ** 3) ** 3
        X = np.column_stack([np.ones_like(xs), xs - i])
        A = X.T @ (X * wts[:, None])
        b = X.T @ (wts * ys)
        try:
            coef = np.linalg.solve(A, b)
        except np.linalg.LinAlgError:
            coef = np.linalg.lstsq(A, b, rcond=None)[0]
        out[i] = coef[0]
    return out


def _seasonal_component(detrended, period):
    """Cycle-subseries mean seasonal estimate, centred to zero mean."""
    detrended = np.asarray(detrended, dtype=float)
    n = len(detrended)
    seasonal = np.zeros(n, dtype=float)
    if period < 2 or n < 2 * period:
        return seasonal
    cycle = np.array([detrended[k::period].mean() for k in range(period)])
    cycle = cycle - cycle.mean()
    return cycle[np.arange(n) % period]


def _stl_decompose(y, period=12, iterations=2):
    """Simplified STL decomposition (loess trend + cyclic seasonal + residual)."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return np.zeros(0), np.zeros(0), np.zeros(0)
    trend_window = max(7, period + 1)
    seasonal = np.zeros(n, dtype=float)
    trend = np.zeros(n, dtype=float)
    for _ in range(iterations):
        trend = _loess_smooth(y - seasonal, trend_window)
        seasonal = _seasonal_component(y - trend, period)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full cleansing, RFM, decomposition and segmentation pipeline."""

    RFM_THRESHOLDS = {
        "recency_weeks_high": 4,
        "recency_weeks_mid": 12,
        "frequency_high": 4.0,
        "frequency_mid": 2.0,
        "monetary_high": 2000.0,
        "monetary_mid": 800.0,
    }
    GROWTH_RATIO = 1.05
    STABLE_RATIO = 0.90

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self._integrated = None
        self.processed_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None
        self._integrated = None
        self.processed_df = None

    def data_integration(self):
        """Join, filter and cleanse the loaded tables. Returns the joined DataFrame."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

        # Store dimension: fill missing brand, parse opening date, filter high-value stores
        stores = self.store_df.copy()
        stores["brand_name"] = stores["brand_name"].replace(r"^\s*$", np.nan, regex=True)
        stores["brand_name"] = stores["brand_name"].fillna("Unknown Brand")
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        value_mask = stores["a_value_type"].astype(str).str.strip().isin(HIGH_VALUE_TYPES)
        domain_mask = stores["private_domain_type"].astype(str).str.strip().isin(PRIVATE_DOMAIN_KEEP)
        stores = stores[value_mask & domain_mask]
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: missing value handling and outlier filtering
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]
        sales = sales.drop(columns=["store_id"], errors="ignore")

        # Join store dimension and sales detail via store_key
        joined = sales.merge(stores, on="store_key", how="inner")
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Join sales detail with warehouse information via biz_id
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")
        joined = joined.merge(warehouse[["biz_id", "git_repo"]], on="biz_id", how="left")
        joined["git_repo"] = joined["git_repo"].fillna("unknown")

        # Deduplication on composite key, keeping the latest trans_date
        joined = self._deduplicate(joined)
        joined = joined.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self._integrated = joined
        return joined.copy()

    def _deduplicate(self, df):
        if df.empty:
            return df
        ordered = df.sort_values("trans_date", ascending=False, kind="mergesort")
        return ordered.drop_duplicates(subset=DEDUP_KEYS, keep="first")

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency (avg monthly transactions), monetary (avg monthly amount)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["amount", "trans_date"])
        if d.empty:
            return pd.DataFrame(columns=columns)

        now = datetime.now()
        agg = d.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0)
        agg["months"] = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["txn_count"] / agg["months"]
        agg["monetary"] = agg["total_amount"] / agg["months"]
        return agg[columns].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["amount", "trans_date"])
        if d.empty:
            return pd.DataFrame(columns=columns)
        d["month"] = d["trans_date"].dt.to_period("M")
        monthly = d.groupby(["store_id", "month"])["amount"].sum().reset_index()

        rows = []
        for store_id, g in monthly.groupby("store_id"):
            g = g.sort_values("month")
            idx = pd.period_range(g["month"].min(), g["month"].max(), freq="M")
            series = g.set_index("month")["amount"].reindex(idx, fill_value=0.0).astype(float).values
            trend, seasonal, residual = _stl_decompose(series, period=12)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Value tag from the ratio of STL trend to average monthly amount."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)
        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan
        monetary = base["monetary"].astype(float)
        trend = base["trend"].astype(float).fillna(monetary)
        safe_monetary = monetary.where(monetary > 0, 1.0)
        ratio = pd.Series(
            np.where(monetary > 0, trend / safe_monetary, 1.0),
            index=base.index,
        )
        tags = np.select(
            [ratio >= self.GROWTH_RATIO, ratio >= self.STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    def rfm_segmentation(self, rfm_df):
        """Scores R/F/M in tiers 1-3 (3 = best) and assigns one of 8 segments."""
        df = rfm_df.copy()
        if df.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                df[col] = pd.Series(dtype=object)
            return df
        t = self.RFM_THRESHOLDS
        weeks = df["recency"].astype(float) / 7.0
        freq = df["frequency"].astype(float)
        mon = df["monetary"].astype(float)

        df["R_score"] = np.select(
            [weeks <= t["recency_weeks_high"], weeks <= t["recency_weeks_mid"]],
            [3, 2],
            default=1,
        )
        df["F_score"] = np.select(
            [freq >= t["frequency_high"], freq >= t["frequency_mid"]],
            [3, 2],
            default=1,
        )
        df["M_score"] = np.select(
            [mon >= t["monetary_high"], mon >= t["monetary_mid"]],
            [3, 2],
            default=1,
        )
        segments = []
        for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"]):
            key = (bool(r == 3), bool(f == 3), bool(m == 3))
            segments.append(SEGMENT_MAP[key])
        df["segment"] = segments
        return df.reset_index(drop=True)

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        joined = self.data_integration()
        if joined.empty:
            self.processed_df = pd.DataFrame(columns=list(joined.columns) + PROCESSED_COLUMNS[11:])
            return self.processed_df.copy()

        sales_for_metrics = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(sales_for_metrics)
        decomp = self.time_series_decomposition(sales_for_metrics)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_info = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = joined.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + date_str
        )
        result = result.reset_index(drop=True)
        self.processed_df = result
        return result.copy()
