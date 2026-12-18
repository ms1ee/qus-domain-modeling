"""Data integration, cleansing, feature engineering, RFM segmentation and STL decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
TARGET_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
UNKNOWN_BRAND = "Unknown Brand"
STABLE_RECENCY_DAYS = 90

# Configurable RFM tier thresholds.
#   recency_weeks: lower is better (score 3 if <= high, 2 if <= mid, else 1)
#   frequency:     higher is better (average monthly transactions)
#   monetary:      higher is better (average monthly transaction amount)
DEFAULT_RFM_THRESHOLDS = {
    "recency_weeks": {"high": 4.0, "mid": 12.0},
    "frequency": {"high": 0.5, "mid": 0.25},
    "monetary": {"high": 1000.0, "mid": 500.0},
}

# Key: (R is high, F is high, M is high); a dimension is high only at score 3.
SEGMENT_BY_PATTERN = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}

JOINED_COLUMNS = [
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
]

OUTPUT_COLUMNS = JOINED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_STAT_COLUMNS = [
    "segment",
    "store_count",
    "store_count_proportion",
    "amount",
    "amount_contribution_proportion",
]


# ---------------------------------------------------------------------------
# Numerical helpers (STL-style decomposition implemented with numpy only)
# ---------------------------------------------------------------------------

def _odd_window(w):
    w = int(max(3, w))
    if w % 2 == 0:
        w += 1
    return w


def _loess(x, y, window):
    """Local linear tricube-weighted smoother evaluated at every x."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 2:
        return y.copy()
    w = min(max(int(window), 2), n)
    out = np.empty(n, dtype=float)
    for i in range(n):
        d = np.abs(x - x[i])
        idx = np.argsort(d, kind="stable")[:w]
        h = d[idx].max()
        if h <= 0:
            out[i] = y[i]
            continue
        wt = (1.0 - (d[idx] / h) ** 3) ** 3
        xs = x[idx]
        ys = y[idx]
        total_w = wt.sum()
        if total_w <= 0:
            out[i] = ys.mean()
            continue
        xm = (wt * xs).sum() / total_w
        ym = (wt * ys).sum() / total_w
        var = (wt * (xs - xm) ** 2).sum()
        if var < 1e-12:
            out[i] = ym
        else:
            slope = (wt * (xs - xm) * (ys - ym)).sum() / var
            out[i] = ym + slope * (x[i] - xm)
    return out


def stl_decompose(values, period=12, inner_iter=2):
    """Simplified STL decomposition (loess-based) returning (trend, seasonal, residual)."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.array([], dtype=float)
        return empty, empty.copy(), empty.copy()
    if n < 4:
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
        return trend, seasonal, y - trend - seasonal

    x = np.arange(n, dtype=float)
    p = max(2, min(period, n // 2))
    trend_window = _odd_window(min(n, max(3, 2 * p + 1)))
    seasonal_window = _odd_window(min(7, n))
    low_window = _odd_window(min(n, p))

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner_iter):
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(p):
            idx = np.arange(k, n, p)
            if len(idx) == 0:
                continue
            cycle[idx] = _loess(
                idx.astype(float),
                detrended[idx],
                min(seasonal_window, _odd_window(len(idx))),
            )
        low = _loess(x, cycle, low_window)
        seasonal = cycle - low
        deseasonalized = y - seasonal
        trend = _loess(x, deseasonalized, trend_window)

    residual = y - trend - seasonal
    return trend, seasonal, residual


# ---------------------------------------------------------------------------
# Data processor
# ---------------------------------------------------------------------------

class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self, rfm_thresholds=None):
        self._thresholds = {k: dict(v) for k, v in DEFAULT_RFM_THRESHOLDS.items()}
        if rfm_thresholds:
            for key, value in rfm_thresholds.items():
                self._thresholds[key] = dict(value)
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # -- loading -----------------------------------------------------------

    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # -- integration and cleansing ---------------------------------------------

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._require_loaded()

        # Store dimension: fill missing brand names and keep target stores.
        store = self._store_df.copy()
        brand = store["brand_name"].replace("", np.nan)
        store["brand_name"] = brand.fillna(UNKNOWN_BRAND)
        mask = store["a_value_type"].isin(HIGH_VALUE_TYPES) & store[
            "private_domain_type"
        ].isin(TARGET_PRIVATE_DOMAIN_TYPES)
        store = store[mask].copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # Sales detail: remove NULL amounts and unparseable keys.
        sales = self._sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key", "biz_id"])

        # Warehouse information: one row per business group.
        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"])

        # Multi-table join.
        merged = sales.merge(store, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering.
        merged = merged[
            (merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])
        ]

        # Deduplication on biz_id + trans_date + store_id, keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        merged = merged.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)

        return merged[JOINED_COLUMNS]

    # -- RFM ----------------------------------------------------------------

    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency (days), frequency, monetary."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now()).normalize()
        span_days = (agg["last_date"] - agg["first_date"]).dt.days
        months = np.maximum(span_days / 30.0, 1.0)

        recency = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        frequency = agg["txn_count"] / months
        monetary = agg["total_amount"] / months

        return pd.DataFrame(
            {
                "store_id": agg["store_id"].to_numpy(),
                "recency": recency.to_numpy(),
                "frequency": np.round(frequency.to_numpy(dtype=float), 4),
                "monetary": np.round(monetary.to_numpy(dtype=float), 2),
            },
            columns=RFM_COLUMNS,
        )

    # -- STL --------------------------------------------------------------------

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount series.

        Returns one row per store with:
          trend    - change of the trend component across the series (end minus start)
          seasonal - last seasonal component value
          residual - last residual component value
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["month"] = data["trans_date"].dt.to_period("M")
        monthly = data.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, store_series in monthly.groupby(level="store_id"):
            s = store_series.droplevel("store_id")
            full_range = pd.period_range(s.index.min(), s.index.max(), freq="M")
            values = s.reindex(full_range, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = stl_decompose(values)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1] - trend[0]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        if not rows:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # -- labels -------------------------------------------------------------------

    def generate_value_tags(self, rfm_df, decomp_df):
        """Assign value_tag per store.

        - "Growth High Value": STL trend change is positive
        - "Stable High Value": trend not positive, but last transaction within 90 days
        - "Potential High Value": otherwise
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "recency"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
        else:
            trend_df = pd.DataFrame(columns=["store_id", "trend"])
        merged = base.merge(trend_df, on="store_id", how="left")
        merged["trend"] = pd.to_numeric(merged["trend"], errors="coerce").fillna(0.0)

        trend = merged["trend"].to_numpy(dtype=float)
        recency = merged["recency"].to_numpy(dtype=float)
        tags = np.where(
            trend > 0,
            "Growth High Value",
            np.where(recency <= STABLE_RECENCY_DAYS, "Stable High Value", "Potential High Value"),
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # -- RFM segmentation --------------------------------------------------------

    @staticmethod
    def _score(values, high, mid, higher_is_better=True):
        v = np.asarray(values, dtype=float)
        if higher_is_better:
            return np.where(v >= high, 3, np.where(v >= mid, 2, 1)).astype(int)
        return np.where(v <= high, 3, np.where(v <= mid, 2, 1)).astype(int)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        t = self._thresholds
        r_score = self._score(
            out["recency"].to_numpy(dtype=float) / 7.0,
            t["recency_weeks"]["high"],
            t["recency_weeks"]["mid"],
            higher_is_better=False,
        )
        f_score = self._score(
            out["frequency"].to_numpy(dtype=float),
            t["frequency"]["high"],
            t["frequency"]["mid"],
        )
        m_score = self._score(
            out["monetary"].to_numpy(dtype=float),
            t["monetary"]["high"],
            t["monetary"]["mid"],
        )
        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score
        out["segment"] = [
            SEGMENT_BY_PATTERN[(int(r == 3), int(f == 3), int(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out

    # -- pipeline -----------------------------------------------------------------

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        data = self.data_integration()
        if data.empty:
            return pd.DataFrame(columns=OUTPUT_COLUMNS)

        rfm = self.calculate_rfm_metrics(data)
        decomp = self.time_series_decomposition(data)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_level = seg.merge(tags, on="store_id", how="left")
        store_level = store_level[
            ["store_id", "recency", "frequency", "monetary", "segment", "value_tag"]
        ]

        result = data.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + date_str
        )
        return result[OUTPUT_COLUMNS].reset_index(drop=True)

    def segment_statistics(self):
        """Store count and amount contribution proportion per segment for all processed data."""
        return compute_segment_statistics(self.process_all())


def compute_segment_statistics(df):
    """Compute store count proportion and amount contribution proportion per segment."""
    if df is None or df.empty:
        return pd.DataFrame(columns=SEGMENT_STAT_COLUMNS)

    total_stores = df["store_id"].nunique()
    total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())
    stats = (
        df.groupby("segment")
        .agg(store_count=("store_id", "nunique"), amount=("amount", "sum"))
        .reset_index()
    )
    stats["store_count_proportion"] = stats["store_count"] / total_stores
    if total_amount > 0:
        stats["amount_contribution_proportion"] = stats["amount"] / total_amount
    else:
        stats["amount_contribution_proportion"] = 0.0
    stats = stats[SEGMENT_STAT_COLUMNS].sort_values(
        "store_count", ascending=False
    )
    return stats.reset_index(drop=True)
