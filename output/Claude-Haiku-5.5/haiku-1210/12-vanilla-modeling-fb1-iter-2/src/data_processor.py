"""Data integration, cleansing, feature engineering, RFM segmentation and
STL-style time-series decomposition for high-value store analytics."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DAYS_PER_MONTH = 30
STL_PERIOD = 12
STL_SEASONAL_WINDOW = 7
STL_TREND_SMOOTHER = 7
GROWTH_RATIO = 1.05
STABLE_RATIO = 0.95

# Configurable industry thresholds.
# recency: lower is better (score 3 when <= high, 2 when <= mid, else 1).
# frequency / monetary: higher is better (score 3 when >= high, 2 when >= mid, else 1).
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 30, "mid": 90},
    "frequency": {"high": 4.0, "mid": 2.0},
    "monetary": {"high": 3000.0, "mid": 1000.0},
}

# Keys are (R is high, F is high, M is high); a dimension is high only at score 3.
SEGMENT_BY_TIER = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}
SEGMENT_LABELS = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General New Customer",
    "General Development Customer",
]

STORE_REQUIRED = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_REQUIRED = ["trans_date", "store_key", "biz_id", "amount"]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]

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
    "biz_id",
    "amount",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _require_columns(df, required, name):
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{name} is missing required columns: {missing}")


def _loess(x, y, window):
    """Local linear LOESS smoothing with tricube weights, evaluated at each x."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    n = len(x)
    if n == 0:
        return np.array([], dtype=float)
    if n == 1:
        return y.copy()
    w = int(min(max(int(window), 2), n))
    fitted = np.empty(n, dtype=float)
    for i in range(n):
        d = np.abs(x - x[i])
        order = np.argsort(d, kind="stable")[:w]
        h = d[order[-1]]
        if h <= 0:
            h = 1.0
        u = d[order] / h
        weights = np.clip(1.0 - u ** 3, 0.0, None) ** 3
        sw = np.sqrt(weights)
        design = np.column_stack([np.ones(w), x[order] - x[i]])
        beta = np.linalg.lstsq(design * sw[:, None], y[order] * sw, rcond=None)[0]
        fitted[i] = beta[0]
    return fitted


def _moving_average(values, window):
    return pd.Series(values).rolling(window, center=True, min_periods=1).mean().to_numpy()


def _odd_at_least(value):
    value = max(int(value), 3)
    if value % 2 == 0:
        value += 1
    return value


def _stl_decompose(values, period=STL_PERIOD):
    """Simplified STL decomposition (inner loop, 2 iterations) returning
    trend, seasonal and residual arrays of the same length as values."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return np.array([]), np.array([]), np.array([])
    p = min(period, n // 2)
    if p < 2:
        return y.copy(), np.zeros(n), np.zeros(n)

    trend_window = _odd_at_least(int(np.ceil(1.5 * p / (1 - 1.5 / STL_TREND_SMOOTHER))))
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(2):
        detrended = y - trend
        cycle = np.empty(n)
        for k in range(p):
            idx = np.arange(k, n, p)
            cycle[idx] = _loess(idx, detrended[idx], STL_SEASONAL_WINDOW)
        low = _moving_average(cycle, p)
        low = _moving_average(low, p)
        low = _moving_average(low, 3)
        seasonal = cycle - low
        trend = _loess(np.arange(n), y - seasonal, trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full cleansing and analytics pipeline on the simulated tables."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.rfm_thresholds = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        self.stl_period = STL_PERIOD

    def load_data(self, store_df, sales_df, warehouse_df):
        _require_columns(store_df, STORE_REQUIRED, "store table")
        _require_columns(sales_df, SALES_REQUIRED, "sales table")
        _require_columns(warehouse_df, WAREHOUSE_REQUIRED, "warehouse table")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def data_integration(self):
        """Clean, filter, join and deduplicate the loaded tables.

        Returns the joined rows (all columns of the joined tables) for
        high-value stores only."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

        # Store dimension: fill missing brand names, convert dates, filter.
        store = self.store_df.copy()
        brand = store["brand_name"].astype(object)
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.where(~blank, DEFAULT_BRAND_NAME)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[
            (store["a_value_type"] == HIGH_VALUE_TYPE)
            & (store["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        ]
        store = store.drop_duplicates(subset=["store_key"], keep="first")

        # Warehouse information: one row per business group.
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])

        # Sales detail: type conversion and missing / outlier cleansing.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]

        # Multi-table joins.
        joined = sales.merge(store, on="store_key", how="inner")
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        # Remove transactions earlier than the store opening date.
        before_opening = joined["opening_date"].notna() & (joined["trans_date"] < joined["opening_date"])
        joined = joined[~before_opening]

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest
        # record (first row after sorting by trans_date descending).
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        joined = joined.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return joined.reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """Per store: recency (days to now), frequency (avg monthly transactions),
        monetary (avg monthly transaction amount)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        grouped = data.groupby("store_id")
        first = grouped["trans_date"].min()
        last = grouped["trans_date"].max()
        count = grouped.size().astype(float)
        total = grouped["amount"].sum()

        now = pd.Timestamp(datetime.now())
        recency = (now - last).dt.days.clip(lower=0).astype(int)
        months = ((last - first).dt.days / DAYS_PER_MONTH).clip(lower=1)
        frequency = count / months
        monetary = total / months

        result = pd.DataFrame(
            {
                "store_id": recency.index,
                "recency": recency.values,
                "frequency": frequency.values,
                "monetary": monetary.values,
            }
        )
        return result.reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.
        Returns the latest trend, seasonal and residual values per store."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, sub in data.groupby("store_id"):
            monthly = sub.set_index("trans_date")["amount"].resample("MS").sum()
            trend, seasonal, residual = _stl_decompose(monthly.values, self.stl_period)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        if not rows:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Value tag per store from the STL trend relative to average monthly amount.

        trend ratio >= 1.05 -> "Growth High Value"
        trend ratio >= 0.95 -> "Stable High Value"
        otherwise           -> "Potential High Value"
        Stores without a usable ratio default to "Stable High Value"."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]] if decomp_df is not None and not decomp_df.empty
            else pd.DataFrame({"store_id": [], "trend": []}),
            on="store_id",
            how="left",
        )
        ratio = base["trend"] / base["monetary"].where(base["monetary"] > 0)
        tags = pd.Series("Potential High Value", index=base.index, dtype=object)
        tags[ratio >= STABLE_RATIO] = "Stable High Value"
        tags[ratio >= GROWTH_RATIO] = "Growth High Value"
        tags[ratio.isna()] = "Stable High Value"
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags.values})

    def _score(self, values, dimension, higher_is_better):
        thresholds = self.rfm_thresholds[dimension]
        high, mid = thresholds["high"], thresholds["mid"]
        values = np.asarray(values, dtype=float)
        if higher_is_better:
            return np.where(values >= high, 3, np.where(values >= mid, 2, 1))
        return np.where(values <= high, 3, np.where(values <= mid, 2, 1))

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3, 3 = best) and the segment name."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        out["R_score"] = self._score(out["recency"], "recency", higher_is_better=False)
        out["F_score"] = self._score(out["frequency"], "frequency", higher_is_better=True)
        out["M_score"] = self._score(out["monetary"], "monetary", higher_is_better=True)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (int(r) == 3, int(f) == 3, int(m) == 3)
            segments.append(SEGMENT_BY_TIER[key])
        out["segment"] = segments
        return out

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        joined = self.data_integration()
        if joined.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metric_input = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = joined.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="inner",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={day}"
            for repo, sid, day in zip(result["git_repo"], result["store_id"], dates)
        ]
        result = result.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
