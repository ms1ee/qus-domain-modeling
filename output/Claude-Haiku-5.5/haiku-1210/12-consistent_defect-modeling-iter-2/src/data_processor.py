"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline.

Implements:
  * multi-table join (store <-> sales via store_key, sales <-> warehouse via biz_id)
  * conditional filtering of high-value stores
  * missing-value handling, outlier removal and deduplication
  * RFM metrics, STL time-series decomposition and value-tag generation
  * RFM segmentation into 8 store segment types
"""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"

STORE_REQUIRED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path",
    "private_domain_type", "a_value_type", "opening_date",
]
SALES_REQUIRED_COLUMNS = ["trans_date", "store_key", "biz_id", "amount"]
WAREHOUSE_REQUIRED_COLUMNS = ["biz_id", "git_repo"]

DAYS_PER_MONTH = 30.0
DAYS_PER_WEEK = 7.0
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]

# Configurable industry thresholds.
# recency is measured in weeks since the last transaction (lower is better).
RFM_THRESHOLDS = {
    "recency": {"high_cutoff": 4.0, "low_cutoff": 12.0, "higher_is_better": False},
    "frequency": {"high_cutoff": 4.0, "low_cutoff": 1.0, "higher_is_better": True},
    "monetary": {"high_cutoff": 1000.0, "low_cutoff": 200.0, "higher_is_better": True},
}

# Key: (R is high, F is high, M is high) -- "high" means score 3.
SEGMENT_BY_TIERS = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}

VALUE_TAG_GROWTH = "Growth High Value"
VALUE_TAG_STABLE = "Stable High Value"
VALUE_TAG_POTENTIAL = "Potential High Value"
GROWTH_RATIO = 1.05
STABLE_RATIO = 0.90

STL_PERIOD = 12


# ---------------------------------------------------------------------------
# Low-level numerical helpers (LOESS and a simplified STL)
# ---------------------------------------------------------------------------

def _loess(x, y, xout, window):
    """Local linear regression with tricube weights.

    x, y: 1-D float arrays of observations.
    xout: 1-D float array of evaluation points.
    window: number of nearest neighbours used for each local fit.
    """
    n = len(x)
    xout = np.asarray(xout, dtype=float)
    if n == 0:
        return np.zeros(len(xout))
    if n == 1:
        return np.full(len(xout), float(y[0]))
    k = min(max(int(window), 2), n)
    result = np.empty(len(xout))
    for i, x0 in enumerate(xout):
        dist = np.abs(x - x0)
        idx = np.argsort(dist, kind="stable")[:k]
        dk = dist[idx]
        h = dk.max() * 1.001 + 1e-9
        w = np.clip(1.0 - (dk / h) ** 3, 0.0, None) ** 3
        if w.sum() <= 0:
            w = np.ones(k)
        sw = np.sqrt(w)
        design = np.column_stack([np.ones(k), x[idx] - x0]) * sw[:, None]
        target = y[idx] * sw
        beta = np.linalg.lstsq(design, target, rcond=None)[0]
        result[i] = beta[0]
    return result


def _stl_decompose(values, period=STL_PERIOD, inner_iterations=2):
    """Simplified non-robust STL decomposition.

    Returns (trend, seasonal, residual) arrays of the same length as values.
    Falls back to a pure trend when fewer than two full periods are available.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    x = np.arange(n, dtype=float)

    if n < 2 * period:
        trend = _loess(x, y, x, window=min(max(n, 2), 7))
        return trend, np.zeros(n), y - trend

    # Trend smoother window (STL default heuristic), forced to be odd.
    trend_window = int(np.ceil(1.5 * period / (1.0 - 1.5 / 7.0)))
    if trend_window % 2 == 0:
        trend_window += 1

    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(inner_iterations):
        trend = _loess(x, y - seasonal, x, window=trend_window)
        detrended = y - trend

        # Step 1: cycle-subseries smoothing.
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            m = len(idx)
            if m == 0:
                continue
            sub_x = np.arange(m, dtype=float)
            smoothed = _loess(sub_x, detrended[idx], np.arange(-1, m + 1, dtype=float), window=7)
            cycle[idx] = smoothed[1:-1]

        # Step 2: low-pass filter (two period moving averages + 3-point MA).
        low = pd.Series(cycle).rolling(period, center=True, min_periods=1).mean()
        low = low.rolling(period, center=True, min_periods=1).mean()
        low = low.rolling(3, center=True, min_periods=1).mean().to_numpy()
        low = _loess(x, low, x, window=7)

        # Step 3: seasonal component.
        seasonal = cycle - low

    trend = _loess(x, y - seasonal, x, window=trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


# ---------------------------------------------------------------------------
# Data processor
# ---------------------------------------------------------------------------

class DataProcessor:
    """Runs the full analytics pipeline on loaded store, sales and warehouse tables."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # -- loading ----------------------------------------------------------

    def load_data(self, store_df, sales_df, warehouse_df):
        """Store copies of the three source tables with normalised types."""
        self._check_columns(store_df, STORE_REQUIRED_COLUMNS, "store")
        self._check_columns(sales_df, SALES_REQUIRED_COLUMNS, "sales")
        self._check_columns(warehouse_df, WAREHOUSE_REQUIRED_COLUMNS, "warehouse")

        store = store_df.copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        sales = sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        warehouse = warehouse_df.copy()

        self.store_df = store
        self.sales_df = sales
        self.warehouse_df = warehouse

    @staticmethod
    def _check_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} table is None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} table is missing columns: {missing}")

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # -- integration -----------------------------------------------------

    def data_integration(self):
        """Join store, sales and warehouse tables and apply high-value filters."""
        self._ensure_loaded()
        store = self.store_df
        mask = (
            store["a_value_type"].isin(HIGH_VALUE_TYPES)
            & store["private_domain_type"].isin(VALID_PRIVATE_DOMAIN_TYPES)
        )
        high_stores = store[mask]
        joined = self.sales_df.merge(high_stores, on="store_key", how="inner")
        joined = joined.merge(self.warehouse_df, on="biz_id", how="inner")
        return joined.reset_index(drop=True)

    # -- cleansing -------------------------------------------------------

    def cleanse_data(self, df):
        """Missing-value handling, outlier removal and deduplication."""
        if df is None:
            return pd.DataFrame()
        if df.empty:
            return df.copy()

        out = df.copy()

        # Missing values
        out["brand_name"] = out["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND)
        out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
        out["trans_date"] = pd.to_datetime(out["trans_date"], errors="coerce")
        out = out[out["amount"].notna() & out["trans_date"].notna()]

        # Outliers: amount <= 0 or transaction before the store opening date
        before_opening = out["opening_date"].notna() & (out["trans_date"] < out["opening_date"])
        out = out[(out["amount"] > 0) & ~before_opening]

        # Deduplication on biz_id + trans_date + store_id, keeping the latest
        # record (first row after sorting trans_date in descending order).
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        out = out.sort_index()
        return out.reset_index(drop=True)

    # -- RFM -------------------------------------------------------------

    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency, monetary.

        frequency = transaction count / months, monetary = amount sum / months,
        months = max(1, (last - first).days / 30).
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        grouped = data.groupby("store_id")
        first = grouped["trans_date"].min()
        last = grouped["trans_date"].max()
        count = grouped.size().astype(float)
        total = grouped["amount"].sum()

        months = ((last - first).dt.days / DAYS_PER_MONTH).clip(lower=1.0)
        recency = (now - last).dt.days.clip(lower=0).astype(int)
        frequency = count / months
        monetary = total / months

        rfm = pd.DataFrame({
            "recency": recency,
            "frequency": frequency,
            "monetary": monetary,
        })
        rfm.index.name = "store_id"
        return rfm.reset_index()[RFM_COLUMNS]

    # -- time series -----------------------------------------------------

    def time_series_decomposition(self, df):
        """STL decomposition of each store's monthly amount.

        Returns one row per store with the latest trend, seasonal and residual values.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data["month"] = data["trans_date"].dt.to_period("M")
        monthly = data.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            months = series.index.get_level_values(1)
            s = pd.Series(series.to_numpy(dtype=float),
                          index=pd.PeriodIndex(months, freq="M"))
            full_range = pd.period_range(s.index.min(), s.index.max(), freq="M")
            values = s.reindex(full_range, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(values, STL_PERIOD)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # -- value tags ------------------------------------------------------

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary value and STL trend into a value_tag per store.

        ratio = latest STL trend / average monthly monetary value.
          ratio >= 1.05 -> Growth High Value
          ratio >= 0.90 -> Stable High Value
          otherwise     -> Potential High Value
        Stores without a trend estimate are tagged Stable High Value.
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend = decomp_df[["store_id", "trend"]]
            merged = base.merge(trend, on="store_id", how="left")
        else:
            merged = base.assign(trend=np.nan)

        monetary = merged["monetary"].to_numpy(dtype=float)
        trend_vals = merged["trend"].to_numpy(dtype=float)
        safe_monetary = np.where(monetary > 0, monetary, np.nan)
        ratio = trend_vals / safe_monetary

        tags = np.select(
            [np.isnan(ratio), ratio >= GROWTH_RATIO, ratio >= STABLE_RATIO],
            [VALUE_TAG_STABLE, VALUE_TAG_GROWTH, VALUE_TAG_STABLE],
            default=VALUE_TAG_POTENTIAL,
        )
        return pd.DataFrame({
            "store_id": merged["store_id"].to_numpy(),
            "value_tag": tags,
        })[TAG_COLUMNS]

    # -- segmentation ----------------------------------------------------

    @staticmethod
    def _score(values, cfg):
        """Score 1-3 (3 = best tier) using high and low cutoffs."""
        v = np.asarray(values, dtype=float)
        high = cfg["high_cutoff"]
        low = cfg["low_cutoff"]
        if cfg["higher_is_better"]:
            score = np.where(v >= high, 3, np.where(v < low, 1, 2))
        else:
            score = np.where(v <= high, 3, np.where(v > low, 1, 2))
        return score.astype(int)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the segment name."""
        out = rfm_df.copy() if rfm_df is not None else pd.DataFrame(columns=RFM_COLUMNS)
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        weeks = out["recency"].astype(float) / DAYS_PER_WEEK
        out["R_score"] = self._score(weeks, RFM_THRESHOLDS["recency"])
        out["F_score"] = self._score(out["frequency"], RFM_THRESHOLDS["frequency"])
        out["M_score"] = self._score(out["monetary"], RFM_THRESHOLDS["monetary"])

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (r == 3, f == 3, m == 3)
            segments.append(SEGMENT_BY_TIERS[key])
        out["segment"] = segments
        return out

    # -- pipeline --------------------------------------------------------

    def process_all(self):
        """Run the whole pipeline; returns one row per cleansed transaction."""
        self._ensure_loaded()
        cleaned = self.cleanse_data(self.data_integration())
        if cleaned.empty:
            return pd.DataFrame()

        metric_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = cleaned.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id", how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={dt.strftime('%Y-%m-%d')}"
            for repo, sid, dt in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        return result.reset_index(drop=True)
