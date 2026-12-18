"""Data extraction/integration, cleansing, RFM analytics, STL decomposition,
high-value tagging and the end-to-end processing pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
DEFAULT_WAREHOUSE = "Unknown Warehouse"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
DETAIL_BASE_URL = "https://retail-analytics.example.com/details"
SEASONAL_PERIOD = 12
STL_SEASONAL_WINDOW = 7

# Configurable RFM thresholds (industry-style tiers).
#   recency   : days since last transaction; lower is better
#   frequency : average monthly transactions; higher is better
#   monetary  : average monthly transaction amount; higher is better
# Score 3 = high tier, 2 = medium tier, 1 = low tier.
RFM_THRESHOLDS = {
    "recency": {"high": 30, "medium": 90},
    "frequency": {"high": 1.5, "medium": 0.8},
    "monetary": {"high": 1500.0, "medium": 600.0},
}

# Key: (R is high, F is high, M is high)
SEGMENT_NAMES = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}

REQUIRED_STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
OUTPUT_COLUMNS = [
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


# ----------------------------------------------------------------- helpers
def _odd(value):
    value = max(3, int(value))
    return value if value % 2 == 1 else value + 1


def _loess(y, window):
    """Local linear LOESS smoother with tricube weights (equally spaced x)."""
    y = np.asarray(y, dtype=float)
    n = y.size
    if n == 0:
        return y.copy()
    if n < 3:
        return np.full(n, y.mean())
    window = int(min(max(int(window), 3), n))
    x = np.arange(n, dtype=float)
    fitted = np.empty(n)
    for i in range(n):
        dist = np.abs(x - x[i])
        idx = np.argsort(dist, kind="stable")[:window]
        h = dist[idx].max()
        if h <= 0:
            fitted[i] = y[idx].mean()
            continue
        w = (1.0 - (dist[idx] / h) ** 3) ** 3
        sw = np.sqrt(w)
        design = np.column_stack([np.ones(len(idx)), x[idx] - x[i]])
        beta, _, _, _ = np.linalg.lstsq(design * sw[:, None], y[idx] * sw, rcond=None)
        fitted[i] = beta[0]
    return fitted


def _linear_trend(y):
    y = np.asarray(y, dtype=float)
    if y.size < 2:
        return y.copy()
    x = np.arange(y.size, dtype=float)
    slope, intercept = np.polyfit(x, y, 1)
    return intercept + slope * x


def _stl_decompose(y, period=SEASONAL_PERIOD, seasonal_window=STL_SEASONAL_WINDOW,
                   inner_iterations=2):
    """Simplified STL (Cleveland et al.) decomposition using numpy-only LOESS.

    Returns (trend, seasonal, residual) arrays of the same length as y.
    Series shorter than two periods fall back to a linear trend with no seasonality.
    """
    y = np.asarray(y, dtype=float)
    n = y.size
    if n < 2 * period:
        trend = _linear_trend(y)
        seasonal = np.zeros(n)
        return trend, seasonal, y - trend - seasonal

    trend_window = _odd(int(np.ceil(1.5 * period / (1.0 - 1.5 / seasonal_window))))
    low_window = _odd(period)
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner_iterations):
        detrended = y - trend
        cycle = np.empty(n)
        for phase in range(period):
            idx = np.arange(phase, n, period)
            cycle[idx] = _loess(detrended[idx], seasonal_window)
        low_pass = _loess(cycle, low_window)
        seasonal = cycle - low_pass
        trend = _loess(y - seasonal, trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _is_missing(value):
    return value is None or (not isinstance(value, str) and pd.isna(value))


def _prepare_transactions(df):
    """Return a cleaned frame with store_id, trans_date (datetime), amount (float)."""
    if df is None or len(df) == 0:
        return pd.DataFrame(columns=["store_id", "trans_date", "amount"])
    missing = [c for c in ["store_id", "trans_date", "amount"] if c not in df.columns]
    if missing:
        raise ValueError(f"transaction data is missing columns: {missing}")
    data = df[["store_id", "trans_date", "amount"]].copy()
    data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
    data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
    data = data.dropna(subset=["trans_date", "amount"])
    return data


def _tier_scores(values, thresholds, lower_is_better=False):
    v = np.asarray(values, dtype=float)
    high = thresholds["high"]
    medium = thresholds["medium"]
    if lower_is_better:
        cond_high = v <= high
        cond_medium = v <= medium
    else:
        cond_high = v >= high
        cond_medium = v >= medium
    return np.select([cond_high, cond_medium], [3, 2], default=1).astype(int)


class DataProcessor:
    """Runs cleansing, feature engineering, RFM segmentation and tagging."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        for name, df, required in (
            ("store_df", store_df, REQUIRED_STORE_COLUMNS),
            ("sales_df", sales_df, REQUIRED_SALES_COLUMNS),
            ("warehouse_df", warehouse_df, REQUIRED_WAREHOUSE_COLUMNS),
        ):
            if df is None:
                raise ValueError(f"{name} must not be None")
            missing = [c for c in required if c not in df.columns]
            if missing:
                raise ValueError(f"{name} is missing columns: {missing}")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _ensure_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("no data loaded; call load_data() first")

    # ------------------------------------------- extraction / cleansing / join
    def data_integration(self):
        """Clean, filter (High Value stores only), join and deduplicate the tables."""
        self._ensure_loaded()

        # Store dimension: fill missing brand names, keep High Value stores.
        stores = self._store_df.copy()
        stores["brand_name"] = stores["brand_name"].apply(
            lambda v: DEFAULT_BRAND if _is_missing(v) or str(v).strip() == ""
            else str(v).strip()
        )
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores = stores[stores["a_value_type"] == HIGH_VALUE_TYPE]
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: type conversion and NULL amount removal.
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["biz_id"] = sales["biz_id"].apply(
            lambda v: None if _is_missing(v) else str(v)
        )
        sales["store_key"] = sales["store_key"].apply(
            lambda v: None if _is_missing(v) else str(v)
        )
        sales = sales.dropna(subset=["trans_date", "amount", "biz_id", "store_key"])

        # Join store dimension via store_key (inner: only High Value stores remain).
        df = sales.merge(stores, on="store_key", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening.
        df = df[(df["amount"] > 0) & (df["trans_date"] >= df["opening_date"])]

        # Deduplication on biz_id + trans_date + store_id, keeping the latest record.
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        # Join warehouse information via biz_id.
        warehouse = self._warehouse_df[REQUIRED_WAREHOUSE_COLUMNS].copy()
        warehouse["biz_id"] = warehouse["biz_id"].astype(str)
        warehouse = warehouse.drop_duplicates(subset=["biz_id"], keep="first")
        df = df.merge(warehouse, on="biz_id", how="left")
        df["git_repo"] = df["git_repo"].fillna(DEFAULT_WAREHOUSE)

        df = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return df.reset_index(drop=True)

    # ----------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
        data = _prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now()).normalize()
        stats = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (stats["last_date"] - stats["first_date"]).dt.days.astype(float)
        months = np.maximum(span_days.to_numpy() / 30.0, 1.0)
        recency = (now - stats["last_date"]).dt.days.clip(lower=0).astype(int)

        result = pd.DataFrame(
            {
                "store_id": stats["store_id"].to_numpy(),
                "recency": recency.to_numpy(),
                "frequency": stats["tx_count"].to_numpy() / months,
                "monetary": stats["total_amount"].to_numpy() / months,
            },
            columns=RFM_COLUMNS,
        )
        return result

    # ------------------------------------------------------ STL decomposition
    def time_series_decomposition(self, df):
        """One row per store: trend, seasonal, residual (latest monthly values)
        of the store's average monthly transaction amount series."""
        data = _prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = data.groupby(["store_id", "month"])["amount"].mean()

        records = []
        for store_id, series in monthly.groupby(level=0):
            s = series.droplevel(0).sort_index()
            full_index = pd.date_range(s.index.min(), s.index.max(), freq="MS")
            s = s.reindex(full_index).interpolate(limit_direction="both")
            values = s.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(values, SEASONAL_PERIOD)
            records.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(records, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------ value tagging
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag, combining RFM metrics and STL trend.

        The average transaction amount (monetary / frequency) is compared with the
        latest STL trend value of the average monthly transaction amount series.
        """
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=TAG_COLUMNS)

        rfm = rfm_df[RFM_COLUMNS].copy()
        if decomp_df is not None and len(decomp_df) > 0 and "trend" in decomp_df.columns:
            trend_df = decomp_df[["store_id", "trend"]].copy()
            trend_df["trend"] = pd.to_numeric(trend_df["trend"], errors="coerce")
        else:
            trend_df = pd.DataFrame({"store_id": [], "trend": []})
        merged = rfm.merge(trend_df, on="store_id", how="left")

        frequency = merged["frequency"].astype(float).to_numpy()
        monetary = merged["monetary"].astype(float).to_numpy()
        ticket = np.where(frequency > 0, monetary / np.where(frequency > 0, frequency, 1.0),
                          monetary)
        trend = pd.to_numeric(merged["trend"], errors="coerce").to_numpy(dtype=float)
        trend = np.where(np.isnan(trend), ticket, trend)

        tags = np.select(
            [trend >= ticket, trend >= 0.8 * ticket],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags},
                            columns=TAG_COLUMNS)

    # ------------------------------------------------------ RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and the 8-way segment label."""
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"])

        out = rfm_df.copy().reset_index(drop=True)
        out["R_score"] = _tier_scores(out["recency"], RFM_THRESHOLDS["recency"],
                                      lower_is_better=True)
        out["F_score"] = _tier_scores(out["frequency"], RFM_THRESHOLDS["frequency"])
        out["M_score"] = _tier_scores(out["monetary"], RFM_THRESHOLDS["monetary"])

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (int(r == 3), int(f == 3), int(m == 3))
            segments.append(SEGMENT_NAMES[key])
        out["segment"] = segments
        return out

    # ------------------------------------------------------ full pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=OUTPUT_COLUMNS)

        rfm = self.calculate_rfm_metrics(df)
        segmented = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(df)
        tags = self.generate_value_tags(rfm, decomp)

        rfm_part = segmented[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = df.merge(rfm_part, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_text = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_BASE_URL + "/" + result["store_id"].astype(str) + "/" + date_text
        )

        result = result.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        result = result.reset_index(drop=True)
        for col in OUTPUT_COLUMNS:
            if col not in result.columns:
                result[col] = np.nan
        return result[OUTPUT_COLUMNS]
