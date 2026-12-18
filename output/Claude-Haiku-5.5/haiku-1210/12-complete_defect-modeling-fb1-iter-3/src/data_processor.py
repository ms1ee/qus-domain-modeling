"""Data cleansing, feature engineering, RFM segmentation and STL decomposition."""

import numpy as np
import pandas as pd
from datetime import datetime


HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DETAIL_LINK_TEMPLATE = (
    "https://retail-analytics.example.com/stores/{store_id}/transactions?trans_date={trans_date}"
)
SALES_DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
STORE_DIM_COLUMNS = [
    "store_key",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
STATS_COLUMNS = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "trans_date",
    "amount",
    "biz_id",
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


# ----------------------------------------------------------------------
# Numerical helpers (STL-style decomposition implemented with numpy)
# ----------------------------------------------------------------------
def _loess(values, window):
    """Local linear LOESS smoothing with tricube weights."""
    y = np.asarray(values, dtype=float)
    n = y.size
    if n <= 2:
        return y.copy()
    window = int(min(max(window, 2), n))
    half = window // 2
    x = np.arange(n, dtype=float)
    fitted = np.empty(n)
    for i in range(n):
        start = min(max(0, i - half), n - window)
        xs = x[start:start + window]
        ys = y[start:start + window]
        dist = np.abs(xs - i)
        h = dist.max() + 1.0
        weights = np.clip(1.0 - (dist / h) ** 3, 0.0, None) ** 3
        if weights.sum() <= 0:
            fitted[i] = ys.mean()
            continue
        sw = np.sqrt(weights)
        design = np.column_stack([np.ones(window), xs - i]) * sw[:, None]
        beta, _, _, _ = np.linalg.lstsq(design, ys * sw, rcond=None)
        fitted[i] = beta[0]
    return fitted


def _odd_window(n, preferred):
    """Largest odd window not exceeding n and not larger than preferred."""
    value = min(preferred, n)
    if value % 2 == 0:
        value -= 1
    return max(value, 3)


def _stl_decompose(y, period=12, inner_iter=2):
    """Simplified STL decomposition. Returns the latest (trend, seasonal, residual)."""
    series = np.asarray(y, dtype=float)
    n = series.size
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 4:
        level = float(series.mean())
        return level, 0.0, float(series[-1] - level)

    period = max(2, min(period, n // 2))
    seasonal_window = 7
    trend_window = _odd_window(n, int(1.5 * period) + 1)

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner_iter):
        detrended = series - trend
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            cycle[idx] = _loess(detrended[idx], seasonal_window)
        low_pass = _loess(cycle, period)
        seasonal = cycle - low_pass
        deseasonalised = series - seasonal
        trend = _loess(deseasonalised, trend_window)

    residual = series - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Runs the cleansing, analytics and segmentation pipeline."""

    # Configurable industry thresholds
    RECENCY_THRESHOLDS = {"high": 30, "medium": 90}        # days since last transaction (lower is better)
    FREQUENCY_THRESHOLDS = {"high": 3.0, "medium": 1.5}    # average monthly transactions
    MONETARY_THRESHOLDS = {"high": 2000.0, "medium": 800.0}  # average monthly amount
    GROWTH_RATIO = 1.05
    STABLE_RATIO = 0.95
    STL_PERIOD = 12

    # Segment mapping keyed by (R high, F high, M high), ordered as in the specification
    SEGMENT_NAMES = {
        (True, True, True): "High-Value Customer",
        (False, True, True): "Important Retention Customer",
        (True, False, True): "Important Development Customer",
        (False, False, True): "Important Recovery Customer",
        (True, True, False): "General Value Customer",
        (False, True, False): "General Retained Customer",
        (True, False, False): "General Development Customer",
        (False, False, False): "General New Customer",
    }
    SEGMENT_ORDER = list(SEGMENT_NAMES.values())

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy() if store_df is not None else None
        self._sales_df = sales_df.copy() if sales_df is not None else None
        self._warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    # ------------------------------------------------------------------
    # Cleansing and integration
    # ------------------------------------------------------------------
    def _clean_store_dimension(self, store_df):
        stores = store_df.copy()
        stores["store_key"] = stores["store_key"].astype(str).str.strip()
        brand = stores["brand_name"].astype("object")
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.mask(blank, DEFAULT_BRAND_NAME)
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")
        return stores

    def _clean_sales(self, sales_df, high_value_dim):
        sales = sales_df.copy()
        sales["store_key"] = sales["store_key"].astype(str).str.strip()
        sales["biz_id"] = sales["biz_id"].astype("object")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        # Missing values: remove NULL amounts (and unparseable dates)
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Join with high-value store dimension (also enforces the High Value filter)
        sales = sales.merge(high_value_dim, on="store_key", how="inner")

        # Outliers: non-positive amounts and transactions before store opening
        sales = sales[sales["amount"] > 0]
        sales = sales[sales["trans_date"] >= sales["opening_date"]]

        # Deduplication: keep the latest record per composite key
        sales = (
            sales.sort_values("trans_date", ascending=False, kind="mergesort")
            .drop_duplicates(subset=SALES_DEDUP_KEYS, keep="first")
            .sort_values(["trans_date", "store_id"], kind="mergesort")
            .reset_index(drop=True)
        )
        return sales

    def data_integration(self):
        """Return joined and filtered rows of the loaded tables."""
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        stores = self._clean_store_dimension(self._store_df)
        high_value = stores[stores["a_value_type"] == HIGH_VALUE_TYPE][STORE_DIM_COLUMNS]
        sales = self._clean_sales(self._sales_df, high_value)

        warehouse = self._warehouse_df[WAREHOUSE_COLUMNS].copy()
        warehouse["biz_id"] = warehouse["biz_id"].astype("object")
        warehouse = warehouse.drop_duplicates(subset=["biz_id"], keep="first")
        integrated = sales.merge(warehouse, on="biz_id", how="left")
        return integrated.reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        stats = (
            data.groupby("store_id")
            .agg(
                last_date=("trans_date", "max"),
                first_date=("trans_date", "min"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        stats["recency"] = (now - stats["last_date"]).dt.days.clip(lower=0).astype(int)
        stats["months"] = ((stats["last_date"] - stats["first_date"]).dt.days / 30.0).clip(lower=1.0)
        stats["frequency"] = stats["tx_count"] / stats["months"]
        stats["monetary"] = stats["total_amount"] / stats["months"]
        return stats[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------
    # STL time-series decomposition
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """Return one row per store: store_id, trend, seasonal, residual (latest values)."""
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            months = group["trans_date"].dt.to_period("M").dt.to_timestamp()
            monthly = group["amount"].groupby(months).sum().sort_index()
            full_index = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            series = monthly.reindex(full_index, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(series, period=self.STL_PERIOD)
            rows.append(
                {"store_id": store_id, "trend": trend, "seasonal": seasonal, "residual": residual}
            )
        return pd.DataFrame(rows, columns=cols)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store: store_id, value_tag."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "recency", "monetary"]].reset_index(drop=True)
        if decomp_df is not None and not decomp_df.empty:
            trend_frame = decomp_df[["store_id", "trend"]].drop_duplicates(subset=["store_id"])
            merged = base.merge(trend_frame, on="store_id", how="left")
        else:
            merged = base.assign(trend=np.nan)

        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        recency = merged["recency"].to_numpy(dtype=float)
        has_trend = ~np.isnan(trend)
        safe_monetary = np.where(monetary > 0, monetary, 1.0)
        ratio = np.where((monetary > 0) & has_trend, trend / safe_monetary, 0.0)
        recent = recency <= self.RECENCY_THRESHOLDS["medium"]

        tags = np.select(
            [
                has_trend & recent & (ratio >= self.GROWTH_RATIO),
                has_trend & recent & (ratio >= self.STABLE_RATIO),
            ],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags}, columns=cols)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    @staticmethod
    def _score(values, thresholds, lower_is_better):
        arr = np.asarray(values, dtype=float)
        if lower_is_better:
            conditions = [arr <= thresholds["high"], arr <= thresholds["medium"]]
        else:
            conditions = [arr >= thresholds["high"], arr >= thresholds["medium"]]
        return np.select(conditions, [3, 2], default=1).astype(int)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        out_cols = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=out_cols)

        out = rfm_df.copy().reset_index(drop=True)
        out["R_score"] = self._score(out["recency"], self.RECENCY_THRESHOLDS, lower_is_better=True)
        out["F_score"] = self._score(out["frequency"], self.FREQUENCY_THRESHOLDS, lower_is_better=False)
        out["M_score"] = self._score(out["monetary"], self.MONETARY_THRESHOLDS, lower_is_better=False)
        out["segment"] = [
            self.SEGMENT_NAMES[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    def segment_statistics(self, df):
        """Store count and transaction amount proportions for each segment type."""
        if df is None or df.empty or "segment" not in df.columns:
            return pd.DataFrame(columns=STATS_COLUMNS)

        total_stores = df["store_id"].nunique()
        total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())
        rows = []
        for segment in self.SEGMENT_ORDER:
            subset = df[df["segment"] == segment]
            store_count = int(subset["store_id"].nunique())
            amount_total = float(pd.to_numeric(subset["amount"], errors="coerce").sum())
            rows.append(
                {
                    "segment": segment,
                    "store_count": store_count,
                    "store_ratio": store_count / total_stores if total_stores else 0.0,
                    "amount_total": amount_total,
                    "amount_ratio": amount_total / total_amount if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=STATS_COLUMNS)

    def filter_by_segment(self, df, segment=None):
        """Return rows of df belonging to the given segment type (None or 'all' keeps everything)."""
        if df is None or df.empty or segment is None or str(segment).strip().lower() in ("", "all"):
            return df
        return df[df["segment"] == segment]

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        rfm = self.calculate_rfm_metrics(integrated)
        decomposition = self.time_series_decomposition(integrated)
        tags = self.generate_value_tags(rfm, decomposition)
        segmented = self.rfm_segmentation(rfm)

        result = integrated.copy()
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result = result.merge(
            segmented[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        date_strings = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            DETAIL_LINK_TEMPLATE.format(store_id=sid, trans_date=d)
            for sid, d in zip(result["store_id"], date_strings)
        ]
        return result.reset_index(drop=True)
