"""Data integration, cleansing, feature engineering and RFM segmentation.

Pipeline:
  load_data -> data_integration (join, filter, cleanse, deduplicate)
            -> calculate_rfm_metrics / time_series_decomposition
            -> generate_value_tags / rfm_segmentation
            -> process_all (one row per transaction with all results)
"""

from datetime import datetime

import numpy as np
import pandas as pd


# The PRD names the high-value type both as 'High' (Section 2.1) and as
# 'High Value' (Overview). Both spellings are accepted.
HIGH_VALUE_TYPES = ["High", "High Value"]
ALLOWED_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# STL configuration: monthly seasonality
STL_PERIOD = 12
# Relative monthly trend slope thresholds (slope / average monthly amount)
TREND_THRESHOLD = 0.02

# Configurable RFM thresholds (industry-style defaults)
RECENCY_WEEKS_HIGH = 4      # R score 3 if weeks since last transaction <= 4
RECENCY_WEEKS_MID = 26      # R score 2 if <= 26 weeks, otherwise 1
FREQUENCY_HIGH = 1.0        # F score 3 if average monthly transactions >= 1.0
FREQUENCY_MID = 0.5         # F score 2 if >= 0.5, otherwise 1
MONETARY_HIGH = 8000.0      # M score 3 if average monthly amount >= 8000
MONETARY_MID = 3000.0       # M score 2 if >= 3000, otherwise 1

# (R high, F high, M high) -> segment name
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
SEGMENT_NAMES = list(SEGMENT_MAP.values())

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_COLUMNS = [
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


# ---------------------------------------------------------------------- #
# Numerical helpers (LOESS-based STL, implemented with numpy only)
# ---------------------------------------------------------------------- #
def _loess(x, y, k):
    """Tricube-weighted local linear regression evaluated at every x."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    n = len(x)
    if n == 0:
        return np.array([], dtype=float)
    if n < 3:
        return np.full(n, float(np.mean(y)))

    k = int(min(max(k, 2), n))
    out = np.empty(n, dtype=float)
    for i in range(n):
        d = np.abs(x - x[i])
        order = np.argsort(d, kind="stable")[:k]
        dd = d[order]
        h = dd.max()
        if h <= 0:
            w = np.ones(k)
        else:
            u = np.clip(dd / h, 0.0, 1.0)
            w = (1.0 - u ** 3) ** 3
        if w.sum() <= 0:
            w = np.ones(k)
        sw = np.sqrt(w)
        design = np.column_stack([np.ones(k), x[order] - x[i]])
        beta = np.linalg.lstsq(design * sw[:, None], y[order] * sw, rcond=None)[0]
        out[i] = beta[0]
    return out


def _stl_decompose(y, period=STL_PERIOD):
    """Simplified STL: inner loop of LOESS trend smoothing and cycle-subseries smoothing.

    Returns (trend, seasonal, residual) arrays of the same length as y.
    Seasonality is only estimated when at least two full periods are available.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return np.array([]), np.array([]), np.array([])

    x = np.arange(n, dtype=float)
    use_seasonal = n >= 2 * period
    if use_seasonal:
        trend_span = min(n, 2 * period + 1)
    else:
        trend_span = min(n, max(3, n // 2 + 1))

    seasonal = np.zeros(n)
    trend = np.zeros(n)
    iterations = 2 if use_seasonal else 1
    for _ in range(iterations):
        trend = _loess(x, y - seasonal, trend_span)
        if use_seasonal:
            detrended = y - trend
            cycle = np.zeros(n)
            for p in range(period):
                idx = np.arange(p, n, period)
                cycle[idx] = _loess(idx.astype(float), detrended[idx], 7)
            seasonal = cycle - cycle.mean()

    residual = y - trend - seasonal
    return trend, seasonal, residual


def _linear_slope(values):
    values = np.asarray(values, dtype=float)
    if len(values) < 2:
        return 0.0
    x = np.arange(len(values), dtype=float)
    design = np.column_stack([np.ones(len(values)), x])
    beta = np.linalg.lstsq(design, values, rcond=None)[0]
    return float(beta[1])


def _align_join_keys(left, right, key):
    """Return copies of left/right whose `key` column has a compatible dtype.

    Keys are compared numerically when both sides can be parsed as numbers,
    otherwise as stripped strings. This prevents silent empty joins caused by
    int-vs-string or float-vs-int mismatches.
    """
    left = left.copy()
    right = right.copy()
    lk = left[key]
    rk = right[key]
    lnum = pd.to_numeric(lk, errors="coerce")
    rnum = pd.to_numeric(rk, errors="coerce")
    if lnum.notna().all() and rnum.notna().all():
        left[key] = lnum
        right[key] = rnum
    else:
        left[key] = lk.astype(str).str.strip()
        right[key] = rk.astype(str).str.strip()
    return left, right


class DataProcessor:
    """Loads simulated tables, cleanses them and computes all analytics features."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self._sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self._warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    # ------------------------------------------------------------------ #
    # Integration and cleansing
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        # Store dimension: fill missing brand names, keep high-value stores only
        stores = self._store_df.copy()
        if "brand_name" not in stores.columns:
            stores["brand_name"] = None
        brand = stores["brand_name"].astype(object)
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.where(~blank, DEFAULT_BRAND_NAME)
        if "opening_date" in stores.columns:
            stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        if "a_value_type" in stores.columns:
            stores = stores[stores["a_value_type"].astype(str).str.strip().isin(HIGH_VALUE_TYPES)]
        if "private_domain_type" in stores.columns:
            stores = stores[stores["private_domain_type"].astype(str).str.strip().isin(ALLOWED_PRIVATE_DOMAIN_TYPES)]

        # Sales detail: drop NULL amounts, parse dates
        sales = self._sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["trans_date"])
        if "store_id" in sales.columns:
            sales = sales.drop(columns=["store_id"])  # store_id comes from the store dimension

        # Join sales with stores on store_key (dtype-aligned)
        sales, stores = _align_join_keys(sales, stores, "store_key")
        merged = sales.merge(stores, on="store_key", how="inner")

        # Outlier filtering: non-positive amounts and dates before store opening
        mask = merged["amount"] > 0
        if "opening_date" in merged.columns:
            mask &= merged["trans_date"] >= merged["opening_date"]
        merged = merged[mask]

        # Deduplication on composite key, keeping latest transaction (trans_date desc, first)
        merged = merged.sort_values("trans_date", ascending=False, kind="stable")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        # Join with warehouse information on biz_id (dtype-aligned)
        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"])
        merged, warehouse = _align_join_keys(merged, warehouse, "biz_id")
        result = merged.merge(warehouse, on="biz_id", how="inner")
        result = result.sort_values(["biz_id", "trans_date"], kind="stable").reset_index(drop=True)
        return result

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Per store: recency (days), frequency (avg monthly transactions), monetary (avg monthly amount)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        now = pd.Timestamp(datetime.now())
        rows = []
        for store_id, group in data.groupby("store_id", sort=True):
            last = group["trans_date"].max()
            first = group["trans_date"].min()
            months = max((last - first).days / 30.0, 1.0)
            recency = max((now - last).days, 0)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": float(recency),
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    # ------------------------------------------------------------------ #
    # Time series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly average transaction amount.

        Output per store:
          trend    - slope of the trend component (amount change per month)
          seasonal - mean absolute seasonal component
          residual - standard deviation of the residual component
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id", sort=True):
            series = group.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").mean()
            monthly = monthly.interpolate(limit_direction="both")
            y = monthly.to_numpy(dtype=float)
            if len(y) == 0 or np.isnan(y).all():
                continue
            trend, seasonal, residual = _stl_decompose(y, STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": _linear_slope(trend),
                    "seasonal": float(np.mean(np.abs(seasonal))) if len(seasonal) else 0.0,
                    "residual": float(np.std(residual)) if len(residual) else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store by combining its RFM monetary level with its STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend = decomp_df[["store_id", "trend"]]
            base = base.merge(trend, on="store_id", how="left")
        else:
            base["trend"] = np.nan
        base["trend"] = base["trend"].fillna(0.0)

        denom = base["monetary"].abs().clip(lower=1e-9)
        relative_slope = base["trend"] / denom

        def _tag(rel):
            if rel > TREND_THRESHOLD:
                return "Growth High Value"
            if rel >= -TREND_THRESHOLD:
                return "Stable High Value"
            return "Potential High Value"

        tags = [_tag(v) for v in relative_slope.tolist()]
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags}, columns=TAG_COLUMNS)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M in tiers 1-3 (3 = best) and assign one of 8 segments."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        weeks = out["recency"].astype(float) / 7.0
        out["R_score"] = np.where(
            weeks <= RECENCY_WEEKS_HIGH, 3, np.where(weeks <= RECENCY_WEEKS_MID, 2, 1)
        ).astype(int)
        freq = out["frequency"].astype(float)
        out["F_score"] = np.where(
            freq >= FREQUENCY_HIGH, 3, np.where(freq >= FREQUENCY_MID, 2, 1)
        ).astype(int)
        mon = out["monetary"].astype(float)
        out["M_score"] = np.where(
            mon >= MONETARY_HIGH, 3, np.where(mon >= MONETARY_MID, 2, 1)
        ).astype(int)

        segments = [
            SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = pd.Series(segments, index=out.index, dtype=object)
        return out

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        joined = self.data_integration()
        if joined.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = joined.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d.strftime('%Y-%m-%d')}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        return result.reset_index(drop=True)
