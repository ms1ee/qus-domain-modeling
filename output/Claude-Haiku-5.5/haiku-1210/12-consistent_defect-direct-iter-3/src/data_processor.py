"""Data integration, cleansing, feature engineering, RFM segmentation and
time-series decomposition for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------- #
# Configuration
# ---------------------------------------------------------------------- #
HIGH_VALUE_TYPES = ("High", "High Value")
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
STL_PERIOD = 12

# RFM industry thresholds (configurable)
R_THRESHOLD_WEEKS_HIGH = 4      # recency <= 4 weeks  -> score 3
R_THRESHOLD_WEEKS_MID = 12      # recency <= 12 weeks -> score 2, else 1
F_THRESHOLD_HIGH = 8.0          # avg monthly transactions >= 8 -> score 3
F_THRESHOLD_MID = 3.0           # >= 3 -> score 2, else 1
M_THRESHOLD_HIGH = 2000.0       # avg monthly amount >= 2000 -> score 3
M_THRESHOLD_MID = 500.0         # >= 500 -> score 2, else 1

# Key: (R is high, F is high, M is high) where "high" means score 3.
SEGMENT_NAMES = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}

STORE_REQUIRED = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_OUTPUT_COLUMNS = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]

PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _check_columns(df, required, name):
    if df is None or not isinstance(df, pd.DataFrame):
        raise TypeError(f"{name} must be a pandas DataFrame")
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{name} is missing required columns: {missing}")


# ---------------------------------------------------------------------- #
# Time-series helpers (STL-style decomposition implemented with numpy)
# ---------------------------------------------------------------------- #
def _loess(y, window):
    """Local linear regression smoother with tricube weights."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return y.copy()
    if n < 3:
        return np.full(n, y.mean())

    k = int(min(max(window, 3), n))
    half = k // 2
    idx = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)

    for i in range(n):
        lo = min(max(i - half, 0), n - k)
        hi = lo + k
        dx = idx[lo:hi] - i
        ys = y[lo:hi]
        dist = np.abs(dx)
        h = dist.max() + 1.0
        w = (1.0 - (dist / h) ** 3) ** 3

        s0 = w.sum()
        s1 = (w * dx).sum()
        s2 = (w * dx * dx).sum()
        t0 = (w * ys).sum()
        t1 = (w * dx * ys).sum()
        det = s0 * s2 - s1 * s1

        if s0 <= 0:
            out[i] = ys.mean()
        elif abs(det) < 1e-12:
            out[i] = t0 / s0
        else:
            out[i] = (s2 * t0 - s1 * t1) / det
    return out


def _stl_decompose(y, period=STL_PERIOD):
    """Simplified STL decomposition returning (trend, seasonal, residual)."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.array([], dtype=float)
        return empty, empty, empty

    trend_window = period + 1 if period % 2 == 0 else period
    trend_window = max(trend_window, 3)
    seasonal_window = 7

    if period < 2 or n < 2 * period:
        # Not enough history for a seasonal cycle: trend-only decomposition.
        trend = _loess(y, min(max(n, 3), trend_window))
        seasonal = np.zeros(n)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(2):
        detrended = y - trend
        cycle = np.zeros(n)
        for p in range(period):
            sub = detrended[p::period]
            cycle[p::period] = _loess(sub, seasonal_window)
        # Remove low-frequency leakage from the cycle-subseries component.
        seasonal = cycle - _loess(cycle, trend_window)
        deseasonalized = y - seasonal
        trend = _loess(deseasonalized, trend_window)

    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full store analytics pipeline on loaded tables."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        _check_columns(store_df, STORE_REQUIRED, "store_df")
        _check_columns(sales_df, SALES_REQUIRED, "sales_df")
        _check_columns(warehouse_df, WAREHOUSE_REQUIRED, "warehouse_df")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data must be loaded with load_data() before processing.")

    # ------------------------------------------------------------------ #
    # Multi-table integration and filtering
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join store, sales and warehouse tables and filter to high-value stores."""
        self._check_loaded()

        stores = self.store_df
        mask = stores["a_value_type"].isin(HIGH_VALUE_TYPES) & stores[
            "private_domain_type"
        ].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        stores = stores.loc[mask]

        warehouses = self.warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")

        joined = self.sales_df.merge(stores, on="store_key", how="inner")
        joined = joined.merge(warehouses, on="biz_id", how="inner")
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Cleansing and deduplication
    # ------------------------------------------------------------------ #
    def _cleanse(self, df):
        if df.empty:
            return df.copy()

        clean = df.copy()

        # Missing values
        clean["brand_name"] = clean["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND_NAME)
        clean["amount"] = pd.to_numeric(clean["amount"], errors="coerce")
        clean = clean.dropna(subset=["amount"])

        clean["trans_date"] = pd.to_datetime(clean["trans_date"], errors="coerce")
        clean["opening_date"] = pd.to_datetime(clean["opening_date"], errors="coerce")
        clean = clean.dropna(subset=["trans_date", "opening_date"])

        # Outlier filtering
        valid = (clean["amount"] > 0) & (clean["trans_date"] >= clean["opening_date"])
        clean = clean.loc[valid]

        # Deduplication on biz_id + trans_date + store_id, keep latest by trans_date desc
        clean = clean.sort_values("trans_date", ascending=False, kind="mergesort")
        clean = clean.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        return clean.sort_values(["store_id", "trans_date"]).reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Return one row per store with recency (days), frequency and monetary."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        agg = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        span_days = (agg["last_date"] - agg["first_date"]).dt.days.astype(float)
        months = np.maximum(span_days / 30.0, 1.0)
        recency = (now - agg["last_date"]).dt.days.astype(float)

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"].values,
                "recency": recency.values,
                "frequency": (agg["txn_count"].astype(float) / months).values,
                "monetary": (agg["total_amount"].astype(float) / months).values,
            },
            columns=RFM_COLUMNS,
        )
        return result

    # ------------------------------------------------------------------ #
    # Time-series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """Decompose each store's monthly amount series.

        Returns one row per store:
          trend    - average per-month slope of the trend component
          seasonal - seasonal component at the latest month
          residual - residual component at the latest month
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.set_index("trans_date")["amount"].resample("MS").sum()
            y = monthly.to_numpy(dtype=float)
            if len(y) == 0:
                continue
            trend, seasonal, residual = _stl_decompose(y, STL_PERIOD)
            n = len(y)
            slope = (trend[-1] - trend[0]) / (n - 1) if n > 1 else 0.0
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(slope),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store with a value_tag using RFM and STL trend results.

        Rules:
          trend > 0                       -> "Growth High Value"
          monetary >= median monetary     -> "Stable High Value"
          otherwise                       -> "Potential High Value"
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        decomp = decomp_df if decomp_df is not None else pd.DataFrame(columns=DECOMP_COLUMNS)
        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp[["store_id", "trend"]] if not decomp.empty else pd.DataFrame(columns=["store_id", "trend"]),
            on="store_id",
            how="left",
        )
        merged["trend"] = merged["trend"].fillna(0.0)
        median_monetary = float(rfm_df["monetary"].median())

        merged["value_tag"] = np.where(
            merged["trend"] > 0,
            "Growth High Value",
            np.where(
                merged["monetary"] >= median_monetary,
                "Stable High Value",
                "Potential High Value",
            ),
        )
        return merged[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 and assign one of 8 segment types."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=SEGMENT_OUTPUT_COLUMNS)

        out = rfm_df.copy()

        weeks = out["recency"].astype(float) / 7.0
        out["R_score"] = np.select(
            [weeks <= R_THRESHOLD_WEEKS_HIGH, weeks <= R_THRESHOLD_WEEKS_MID],
            [3, 2],
            default=1,
        ).astype(int)

        freq = out["frequency"].astype(float)
        out["F_score"] = np.select(
            [freq >= F_THRESHOLD_HIGH, freq >= F_THRESHOLD_MID],
            [3, 2],
            default=1,
        ).astype(int)

        mon = out["monetary"].astype(float)
        out["M_score"] = np.select(
            [mon >= M_THRESHOLD_HIGH, mon >= M_THRESHOLD_MID],
            [3, 2],
            default=1,
        ).astype(int)

        out["segment"] = [
            SEGMENT_NAMES[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Full pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        joined = self.data_integration()
        clean = self._cleanse(joined)

        result_columns = list(joined.columns) + [
            c for c in PROCESSED_EXTRA_COLUMNS if c not in joined.columns
        ]
        if clean.empty:
            return pd.DataFrame(columns=result_columns)

        metric_df = clean[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_df)
        decomp = self.time_series_decomposition(metric_df)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        per_store = rfm[RFM_COLUMNS].merge(seg[["store_id", "segment"]], on="store_id", how="left")
        per_store = per_store.merge(tags, on="store_id", how="left")

        result = clean.merge(per_store, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result.reset_index(drop=True)
