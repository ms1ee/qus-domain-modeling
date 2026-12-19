"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
# Relevant private domain types. None means every non-null type is relevant
# (the PRD does not enumerate them); pass a list to restrict the filter.
RELEVANT_PRIVATE_DOMAIN_TYPES = None
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# Fixed thresholds (used when rfm_mode="fixed").
# recency: days since last transaction (lower is better)
# frequency: average monthly transactions (higher is better)
# monetary: average monthly transaction amount (higher is better)
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 30, "mid": 90},
    "frequency": {"high": 8, "mid": 3},
    "monetary": {"high": 20000, "mid": 5000},
}

# Key: (R_score, F_score, M_score); a dimension is "high" only at score 3.
SEGMENT_MAP = {
    (3, 3, 3): "High-Value Customer",
    (1, 3, 3): "Important Retention Customer",
    (3, 1, 3): "Important Development Customer",
    (1, 1, 3): "Important Recovery Customer",
    (3, 3, 1): "General Value Customer",
    (1, 3, 1): "General Retained Customer",
    (3, 1, 1): "General Development Customer",
    (1, 1, 1): "General New Customer",
}

TREND_TOLERANCE = 0.05
STL_MAX_PERIOD = 12
STL_SEASONAL_WINDOW = 7
STL_INNER_ITERATIONS = 2

PROCESSED_COLUMNS = [
    "store_key",
    "trans_date",
    "amount",
    "biz_id",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]

REQUIRED_STORE_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path",
    "private_domain_type", "a_value_type", "opening_date",
]
REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


def _merge_thresholds(custom):
    merged = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
    for dim, vals in (custom or {}).items():
        if dim in merged:
            merged[dim].update(vals)
    return merged


def _loess(y, window):
    """Local linear LOESS smoother with tricube weights (numpy only)."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return np.array([], dtype=float)
    if n < 3:
        return np.full(n, float(np.mean(y)))
    window = max(3, min(int(window), n))
    half = window // 2
    out = np.empty(n, dtype=float)
    for i in range(n):
        lo = min(max(i - half, 0), n - window)
        hi = lo + window
        x = np.arange(lo, hi) - i
        dist = np.abs(x).astype(float)
        scale = dist.max() + 1.0
        w = (1.0 - (dist / scale) ** 3) ** 3
        w = np.maximum(w, 1e-6)
        coef = np.polyfit(x.astype(float), y[lo:hi], 1, w=np.sqrt(w))
        out[i] = coef[1]
    return out


def _moving_average(x, w):
    if w <= 1:
        return np.asarray(x, dtype=float).copy()
    x = np.asarray(x, dtype=float)
    pad_l = w // 2
    pad_r = w - 1 - pad_l
    xp = np.pad(x, (pad_l, pad_r), mode="edge")
    return np.convolve(xp, np.ones(w) / w, mode="valid")


def _stl_decompose(y):
    """Simplified STL decomposition (LOESS-based) using numpy only.

    Returns (trend, seasonal, residual) arrays of the same length as y.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 4:
        trend = np.full(n, float(np.mean(y)))
        seasonal = np.zeros(n)
        return trend, seasonal, y - trend - seasonal

    period = max(2, min(STL_MAX_PERIOD, n // 2))
    trend_window = min(n, max(3, int(np.ceil(1.5 * period))))
    seasonal_window = min(n, STL_SEASONAL_WINDOW)

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(STL_INNER_ITERATIONS):
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(period):
            sub = detrended[k::period]
            if len(sub) == 0:
                continue
            cycle[k::period] = _loess(sub, seasonal_window)
        seasonal = cycle - _moving_average(cycle, period)
        deseasonalized = y - seasonal
        trend = _loess(deseasonalized, trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _fixed_score(values, thresholds, lower_is_better):
    values = np.asarray(values, dtype=float)
    high = thresholds["high"]
    mid = thresholds["mid"]
    if lower_is_better:
        return np.select([values <= high, values <= mid], [3, 2], default=1)
    return np.select([values >= high, values >= mid], [3, 2], default=1)


def _quantile_score(values, lower_is_better):
    """Balanced tertile scores (1-3) from percentile ranks; 3 = best tier."""
    s = pd.Series(np.asarray(values, dtype=float))
    if lower_is_better:
        s = -s
    pct = s.rank(method="average", pct=True).to_numpy()
    eps = 1e-9
    return np.select([pct > 2.0 / 3.0 + eps, pct > 1.0 / 3.0 + eps], [3, 2], default=1)


class DataProcessor:
    """Integrates, cleans, and analyses high-value store transaction data."""

    def __init__(self, rfm_thresholds=None, relevant_types=None, rfm_mode="quantile"):
        if rfm_mode not in ("quantile", "fixed"):
            raise ValueError("rfm_mode must be 'quantile' or 'fixed'")
        self.rfm_thresholds = _merge_thresholds(rfm_thresholds)
        self.relevant_types = (
            None if relevant_types is None else list(relevant_types)
        )
        self.rfm_mode = rfm_mode
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self._integrated = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self._check_columns(store_df, REQUIRED_STORE_COLUMNS, "store")
        self._check_columns(sales_df, REQUIRED_SALES_COLUMNS, "sales")
        self._check_columns(warehouse_df, REQUIRED_WAREHOUSE_COLUMNS, "warehouse")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self._integrated = None

    @staticmethod
    def _check_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} table is None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} table is missing columns: {missing}")

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    # Integration (join + conditional filtering only)
    # ------------------------------------------------------------------
    def _filter_stores(self):
        s = self.store_df.copy()
        s = s[s["a_value_type"] == HIGH_VALUE_TYPE]
        s = s[s["private_domain_type"].notna()]
        if self.relevant_types is not None:
            s = s[s["private_domain_type"].isin(self.relevant_types)]
        brand = s["brand_name"]
        valid = brand.notna() & (brand.astype(str).str.strip() != "")
        s["brand_name"] = brand.where(valid, DEFAULT_BRAND)
        s["opening_date"] = pd.to_datetime(s["opening_date"], errors="coerce")
        return s.drop_duplicates(subset=["store_key"], keep="first").copy()

    def data_integration(self):
        """Join store dimension, sales detail and warehouse tables.

        Links stores and sales via store_key, sales and warehouse via biz_id,
        and keeps only high-value stores with a relevant private domain type.
        Cleansing and deduplication are performed in process_all().
        """
        self._require_loaded()
        stores = self._filter_stores()
        sales = self.sales_df.drop(columns=["store_id"], errors="ignore")

        joined = sales.merge(stores, on="store_key", how="inner")
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")
        joined = joined.merge(warehouse, on="biz_id", how="inner")
        joined = joined.reset_index(drop=True)

        self._integrated = joined
        return joined.copy()

    # ------------------------------------------------------------------
    # Cleansing
    # ------------------------------------------------------------------
    def cleanse_data(self, df):
        """Remove NULL amounts, non-positive amounts, transactions before the
        store opening date, and deduplicate on (biz_id, trans_date, store_id)
        keeping the latest record."""
        if df is None:
            return pd.DataFrame(columns=PROCESSED_COLUMNS[:11])
        if len(df) == 0:
            return df.copy()
        f = df.copy()
        f["trans_date"] = pd.to_datetime(f["trans_date"], errors="coerce")
        f["amount"] = pd.to_numeric(f["amount"], errors="coerce")
        f = f.dropna(subset=["amount", "trans_date"])
        f = f[f["amount"] > 0]
        if "opening_date" in f.columns:
            opening = pd.to_datetime(f["opening_date"], errors="coerce")
            f = f[f["trans_date"] >= opening]
        f = f.sort_values("trans_date", ascending=False, kind="mergesort")
        f = f.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        f = f.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return f.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    @staticmethod
    def _prepare_amount_frame(df):
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=["store_id", "trans_date", "amount"])
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        return d.dropna(subset=["trans_date", "amount"])

    def calculate_rfm_metrics(self, df):
        """Per-store RFM metrics.

        recency: days from the store's last transaction to datetime.now()
        frequency: transactions per month
        monetary: transaction amount per month
        Months = max((last - first).days / 30, 1).
        """
        cols = ["store_id", "recency", "frequency", "monetary"]
        d = self._prepare_amount_frame(df)
        if d.empty:
            return pd.DataFrame(columns=cols)

        agg = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            count=("amount", "size"),
            total=("amount", "sum"),
        ).reset_index()

        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0)
        agg["frequency"] = agg["count"] / months
        agg["monetary"] = agg["total"] / months
        return agg[cols].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.

        Output per store:
          trend: net change of the trend component over the series (last - first)
          seasonal: amplitude of the seasonal component (max - min)
          residual: standard deviation of the residual component
        """
        cols = ["store_id", "trend", "seasonal", "residual"]
        d = self._prepare_amount_frame(df)
        if d.empty:
            return pd.DataFrame(columns=cols)

        records = []
        for store_id, g in d.groupby("store_id"):
            series = g.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").sum().to_numpy(dtype=float)
            trend, seasonal, resid = _stl_decompose(monthly)
            records.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1] - trend[0]),
                    "seasonal": float(seasonal.max() - seasonal.min()),
                    "residual": float(np.std(resid)),
                }
            )
        return pd.DataFrame(records, columns=cols)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from RFM monetary level and trend direction.

        Relative trend = trend / |monetary|.
          > +TREND_TOLERANCE  -> "Growth High Value"
          < -TREND_TOLERANCE  -> "Potential High Value" (declining, needs development)
          otherwise           -> "Stable High Value"
        """
        cols = ["store_id", "value_tag"]
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and len(decomp_df) > 0:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0

        trend = base["trend"].fillna(0.0).to_numpy(dtype=float)
        scale = np.maximum(np.abs(base["monetary"].to_numpy(dtype=float)), 1.0)
        rel = trend / scale
        tags = np.select(
            [rel > TREND_TOLERANCE, rel < -TREND_TOLERANCE],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def _scores(self, out):
        if self.rfm_mode == "fixed":
            t = self.rfm_thresholds
            r = _fixed_score(out["recency"], t["recency"], lower_is_better=True)
            f = _fixed_score(out["frequency"], t["frequency"], lower_is_better=False)
            m = _fixed_score(out["monetary"], t["monetary"], lower_is_better=False)
        else:
            r = _quantile_score(out["recency"], lower_is_better=True)
            f = _quantile_score(out["frequency"], lower_is_better=False)
            m = _quantile_score(out["monetary"], lower_is_better=False)
        return r, f, m

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-type segment.

        Score 3 = best tier. In quantile mode the top third of stores on a
        dimension scores 3, the middle third 2, the bottom third 1.
        A dimension counts as high only at score 3.
        """
        out = rfm_df.copy()
        if len(out) == 0:
            for c in ["R_score", "F_score", "M_score"]:
                out[c] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        r, f, m = self._scores(out)
        out["R_score"] = r
        out["F_score"] = f
        out["M_score"] = m
        out["segment"] = [
            SEGMENT_MAP[(int(a), int(b), int(c))]
            for a, b, c in zip(r, f, m)
        ]
        return out

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        joined = self.data_integration()
        cleaned = self.cleanse_data(joined)
        if cleaned.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        src = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(src)
        decomp = self.time_series_decomposition(src)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = cleaned.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "git://" + result["git_repo"].astype(str)
            + "/stores/" + result["store_id"].astype(str)
            + "?trans_date=" + dates
        )
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
