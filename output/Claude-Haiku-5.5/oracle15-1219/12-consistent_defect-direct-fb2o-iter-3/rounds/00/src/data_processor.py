"""Data integration, cleansing, RFM segmentation, STL-style decomposition and tagging."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
PRIVATE_DOMAIN_KEEP = ("Headquarters Direct", "Regional Focus")
UNKNOWN_BRAND = "Unknown Brand"
STL_PERIOD = 12
TREND_THRESHOLD = 0.01  # relative monthly trend slope threshold

# Configurable industry-style RFM thresholds.
# Recency: weeks since last transaction, lower is better.
# Frequency: average monthly transactions, higher is better.
# Monetary: average monthly transaction amount, higher is better.
RFM_THRESHOLDS = {
    "recency_weeks": {"high": 4, "mid": 12},
    "frequency": {"high": 1.0, "mid": 0.5},
    "monetary": {"high": 1000.0, "mid": 400.0},
}

# Key: (R is high, F is high, M is high) where high means score 3.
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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]


def _loess_smooth(y, half):
    """Local linear (LOESS-style) smoother with tricube weights."""
    n = len(y)
    out = np.empty(n, dtype=float)
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        idx = np.arange(lo, hi)
        dist = np.abs(idx - i) / (half + 1.0)
        w = np.clip(1.0 - dist ** 3, 0.0, None) ** 3
        sw = np.sqrt(w)
        X = np.column_stack([np.ones(len(idx)), (idx - i).astype(float)])
        beta = np.linalg.lstsq(X * sw[:, None], y[idx] * sw, rcond=None)[0]
        out[i] = beta[0]
    return out


def _stl_decompose(values, period=STL_PERIOD, n_iter=2):
    """Simplified STL decomposition (loess trend + cycle-subseries seasonal).

    Returns (trend, seasonal, residual) arrays of the same length as values.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    seasonal = np.zeros(n)
    if n < 2:
        trend = y.copy()
        return trend, seasonal, y - trend - seasonal
    half = max(period // 2, 1)
    use_season = n >= 2 * period
    trend = y.copy()
    for _ in range(n_iter):
        trend = _loess_smooth(y - seasonal, half)
        if use_season:
            detr = y - trend
            pattern = np.array([detr[k::period].mean() for k in range(period)])
            pattern = pattern - pattern.mean()
            seasonal = pattern[np.arange(n) % period]
    resid = y - trend - seasonal
    return trend, seasonal, resid


def _slope(values):
    values = np.asarray(values, dtype=float)
    if len(values) < 2:
        return 0.0
    return float(np.polyfit(np.arange(len(values)), values, 1)[0])


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self, thresholds=None, trend_threshold=TREND_THRESHOLD):
        self.thresholds = copy.deepcopy(thresholds or RFM_THRESHOLDS)
        self.trend_threshold = trend_threshold
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        # Store dimension: fill missing brand and filter high-value stores.
        stores = self.store_df.copy()
        stores["brand_name"] = (
            stores["brand_name"]
            .replace(r"^\s*$", np.nan, regex=True)
            .fillna(UNKNOWN_BRAND)
        )
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        keep_mask = stores["a_value_type"].isin(HIGH_VALUE_TYPES) & stores[
            "private_domain_type"
        ].isin(PRIVATE_DOMAIN_KEEP)
        stores = stores[keep_mask]

        # Sales detail: remove NULL amounts and invalid dates.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Warehouse information.
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates("biz_id")

        # Multi-table join.
        df = sales.merge(stores, on="store_key", how="inner")
        df = df.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering.
        valid = df["amount"] > 0
        valid &= df["opening_date"].isna() | (df["trans_date"] >= df["opening_date"])
        df = df[valid]

        # Deduplication on composite key, keeping latest trans_date.
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        df = df.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return df

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Per store: recency (days to now), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        now = pd.Timestamp(datetime.now())

        agg = data.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["recency"] = (now - agg["last_date"]).dt.days.astype(float)
        agg["frequency"] = agg["txn_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[RFM_COLUMNS].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly average amount.

        trend: slope of the trend component (average monthly change of amount)
        seasonal / residual: latest value of each component.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        records = []
        for store_id, g in data.groupby("store_id"):
            monthly = g.set_index("trans_date")["amount"].sort_index().resample("MS").mean()
            monthly = monthly.interpolate(limit_direction="both").fillna(0.0)
            trend, seasonal, resid = _stl_decompose(monthly.to_numpy(), period=STL_PERIOD)
            records.append(
                {
                    "store_id": store_id,
                    "trend": _slope(trend),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(resid[-1]),
                }
            )
        return pd.DataFrame(records, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Value tag from relative STL trend slope against average monthly amount."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)
        base = rfm_df[["store_id", "monetary"]].copy()
        trend_df = decomp_df[["store_id", "trend"]] if decomp_df is not None and not decomp_df.empty \
            else pd.DataFrame({"store_id": [], "trend": []})
        merged = base.merge(trend_df, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(0.0)
        denom = merged["monetary"].abs().clip(lower=1e-9)
        rel = merged["trend"] / denom
        merged["value_tag"] = np.select(
            [rel > self.trend_threshold, rel < -self.trend_threshold],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return merged[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        t_r = self.thresholds["recency_weeks"]
        t_f = self.thresholds["frequency"]
        t_m = self.thresholds["monetary"]

        weeks = out["recency"].to_numpy(dtype=float) / 7.0
        r_score = np.select([weeks <= t_r["high"], weeks <= t_r["mid"]], [3, 2], default=1)
        f_vals = out["frequency"].to_numpy(dtype=float)
        f_score = np.select([f_vals >= t_f["high"], f_vals >= t_f["mid"]], [3, 2], default=1)
        m_vals = out["monetary"].to_numpy(dtype=float)
        m_score = np.select([m_vals >= t_m["high"], m_vals >= t_m["mid"]], [3, 2], default=1)

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = [
            SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        df = self.data_integration()
        base_cols = list(df.columns) if not df.empty else []
        extra_cols = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
        if df.empty:
            return pd.DataFrame(columns=base_cols + extra_cols)

        txn = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(txn)
        seg = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(txn)
        tags = self.generate_value_tags(seg, decomp)

        result = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        out = df.merge(result, on="store_id", how="left")
        out["trans_date"] = pd.to_datetime(out["trans_date"])
        out["detail_link"] = (
            "repo://"
            + out["git_repo"].astype(str)
            + "/detail?store_id="
            + out["store_id"].astype(str)
            + "&date="
            + out["trans_date"].dt.strftime("%Y-%m-%d")
        )
        out = out.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return out
