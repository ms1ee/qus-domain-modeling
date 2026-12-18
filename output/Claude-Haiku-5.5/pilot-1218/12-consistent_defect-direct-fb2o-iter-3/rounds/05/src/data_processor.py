"""Data extraction, cleansing, feature engineering, RFM segmentation and
time-series decomposition for high-value store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

# §2.1: retain only high-value stores (a_value_type='High Value', as defined in the overview)
HIGH_VALUE_TYPE = "High Value"
# §2.1: private domain types applied as the analysis scope of the pipeline
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"

GROWTH_RATIO = 1.05
STABLE_RATIO = 0.95

# Configurable RFM thresholds (industry-style defaults).
DEFAULT_RFM_THRESHOLDS = {
    "recency_weeks_high": 4,     # weeks since last transaction <= 4 -> score 3
    "recency_weeks_mid": 12,     # <= 12 -> score 2, else 1
    "frequency_high": 2.0,       # avg monthly transactions >= 2 -> score 3
    "frequency_mid": 1.0,        # >= 1 -> score 2, else 1
    "monetary_high": 1000.0,     # avg monthly amount >= 1000 -> score 3
    "monetary_mid": 500.0,       # >= 500 -> score 2, else 1
}

# Key: (R is high, F is high, M is high) -> segment name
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

REQUIRED_STORE_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path",
    "private_domain_type", "a_value_type", "opening_date",
]
REQUIRED_SALES_COLUMNS = ["store_key", "trans_date", "amount", "biz_id"]
REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


# ---------------------------------------------------------------------- #
# Small numerical helpers for a simplified STL decomposition
# ---------------------------------------------------------------------- #
def _moving_average(values, window):
    if window <= 1 or len(values) == 0:
        return np.asarray(values, dtype=float).copy()
    pad_left = window // 2
    pad_right = window - 1 - pad_left
    padded = np.pad(np.asarray(values, dtype=float), (pad_left, pad_right), mode="edge")
    kernel = np.ones(window) / window
    return np.convolve(padded, kernel, mode="valid")


def _loess(y, x, span):
    """Tricube-weighted local linear regression smoother."""
    y = np.asarray(y, dtype=float)
    x = np.asarray(x, dtype=float)
    n = len(y)
    if n == 0:
        return np.array([], dtype=float)
    k = min(n, max(int(span), 1))
    if k < 3:
        return np.full(n, float(np.mean(y)))
    out = np.empty(n, dtype=float)
    ones = np.ones(n)
    for i in range(n):
        d = np.abs(x - x[i])
        h = np.partition(d, k - 1)[k - 1]
        if h <= 0:
            h = 1.0
        u = np.clip(d / h, 0.0, 1.0)
        w = (1.0 - u ** 3) ** 3
        X = np.column_stack((ones, x - x[i]))
        A = X.T @ (X * w[:, None])
        b = X.T @ (w * y)
        beta = np.linalg.lstsq(A, b, rcond=None)[0]
        out[i] = beta[0]
    return out


def _stl_components(y, period=12, inner_iterations=2):
    """Simplified STL decomposition (loess-based) returning trend, seasonal, residual."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.array([], dtype=float)
        return empty, empty.copy(), empty.copy()
    x = np.arange(n, dtype=float)

    if n < 2 * period:
        # Not enough history for a seasonal cycle: loess trend only.
        if n >= 3:
            trend = _loess(y, x, span=min(n, 7))
        else:
            trend = np.full(n, float(y.mean()))
        seasonal = np.zeros(n)
        return trend, seasonal, y - trend - seasonal

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    trend_span = period if period % 2 == 1 else period + 1
    for _ in range(inner_iterations):
        detrended = y - trend
        cycle = np.empty(n)
        for phase in range(period):
            idx = np.arange(phase, n, period)
            sub = detrended[idx]
            if len(sub) >= 3:
                smooth = _loess(sub, np.arange(len(sub), dtype=float), span=min(len(sub), 7))
            else:
                smooth = np.full(len(sub), float(sub.mean()))
            cycle[idx] = smooth
        low = _moving_average(cycle, period)
        low = _moving_average(low, period)
        low = _moving_average(low, 3)
        seasonal = cycle - low
        deseasonalised = y - seasonal
        trend = _loess(deseasonalised, x, span=trend_span)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full analytics pipeline on the loaded simulated tables."""

    def __init__(self, rfm_thresholds=None):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._thresholds = dict(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self._thresholds.update(rfm_thresholds)

    # ------------------------------------------------------------------ #
    # Extraction
    # ------------------------------------------------------------------ #
    @staticmethod
    def _check_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} must not be None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} is missing columns: {missing}")

    def load_data(self, store_df, sales_df, warehouse_df):
        self._check_columns(store_df, REQUIRED_STORE_COLUMNS, "store_df")
        self._check_columns(sales_df, REQUIRED_SALES_COLUMNS, "sales_df")
        self._check_columns(warehouse_df, REQUIRED_WAREHOUSE_COLUMNS, "warehouse_df")

        store = store_df.copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        sales = sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        wh = warehouse_df.copy().drop_duplicates(subset=["biz_id"], keep="first")

        self._store_df = store
        self._sales_df = sales
        self._warehouse_df = wh

    def _require_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Integration (multi-table join + a_value_type filter)
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Link store dimension -> sales detail via store_key, link sales -> warehouse
        via biz_id. High-value stores (a_value_type='High Value') are retained."""
        self._require_loaded()

        store = self._store_df[self._store_df["a_value_type"] == HIGH_VALUE_TYPE]

        joined = store.merge(self._sales_df, on="store_key", how="inner")
        joined = joined.merge(self._warehouse_df, on="biz_id", how="left")
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Analysis scope (private domain filter, §2.1)
    # ------------------------------------------------------------------ #
    def _scope(self, joined):
        if joined.empty:
            return joined.copy()
        return joined[joined["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Cleansing and deduplication (§2.2)
    # ------------------------------------------------------------------ #
    def _cleanse(self, joined):
        if joined.empty:
            return joined.copy()
        df = joined.copy()

        # Missing value handling: brand name
        blank = df["brand_name"].isna() | df["brand_name"].astype(str).str.strip().eq("")
        df.loc[blank, "brand_name"] = DEFAULT_BRAND

        # Missing value handling: NULL amounts
        df = df[df["amount"].notna()]

        # Outlier filtering
        df = df[df["amount"] > 0]
        df = df[df["trans_date"] >= df["opening_date"]]

        # Rows without a warehouse link cannot produce a data detail link
        df = df[df["git_repo"].notna()]

        # Deduplication on composite key, keep latest trans_date
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        df = df.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return df

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (agg["last_date"] - agg["first_date"]).dt.days.astype(float)
        months = np.maximum(span_days / 30.0, 1.0)

        recency = (now - agg["last_date"]).dt.days.clip(lower=0)
        frequency = agg["txn_count"].astype(float) / months
        monetary = agg["total_amount"].astype(float) / months

        return pd.DataFrame({
            "store_id": agg["store_id"].values,
            "recency": recency.values,
            "frequency": frequency.values,
            "monetary": monetary.values,
        })

    def time_series_decomposition(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, g in data.groupby("store_id"):
            monthly = g.groupby("month")["amount"].sum().sort_index()
            idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(idx, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _stl_components(series, period=12)
            rows.append((store_id, float(trend[-1]), float(seasonal[-1]), float(residual[-1])))

        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan

        monetary = base["monetary"].astype(float).to_numpy()
        trend = base["trend"].astype(float).fillna(pd.Series(monetary, index=base.index)).to_numpy()
        positive = monetary > 0

        conditions = [
            positive & (trend >= GROWTH_RATIO * monetary),
            positive & (trend >= STABLE_RATIO * monetary),
        ]
        choices = ["Growth High Value", "Stable High Value"]
        tags = np.select(conditions, choices, default="Potential High Value")

        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        out_cols = list(RFM_COLUMNS) + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=out_cols)

        out = rfm_df.copy()
        t = self._thresholds
        weeks = out["recency"].astype(float) / 7.0
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        out["R_score"] = np.where(weeks <= t["recency_weeks_high"], 3,
                                  np.where(weeks <= t["recency_weeks_mid"], 2, 1))
        out["F_score"] = np.where(freq >= t["frequency_high"], 3,
                                  np.where(freq >= t["frequency_mid"], 2, 1))
        out["M_score"] = np.where(mon >= t["monetary_high"], 3,
                                  np.where(mon >= t["monetary_mid"], 2, 1))

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (bool(r == 3), bool(f == 3), bool(m == 3))
            segments.append(SEGMENT_MAP[key])
        out["segment"] = segments
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        joined = self._cleanse(self._scope(self.data_integration()))
        if joined.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metric_input = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        seg = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(seg, decomp)

        result = joined.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id", how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d.strftime('%Y-%m-%d')}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        return result.reset_index(drop=True)
