"""Data extraction/integration, cleansing, feature engineering and RFM segmentation.

Note on time-series decomposition: the statsmodels package is not available in this
project (only pandas and numpy are allowed), so an STL-style decomposition is
implemented here: the trend is a centred moving average (window = seasonal period),
the seasonal component is the mean detrended value per position in the cycle
(centred to zero mean), and the residual is what remains.
"""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

STL_PERIOD = 12                 # months per seasonal cycle
GROWTH_TREND_THRESHOLD = 0.0    # slope of trend above this -> growth
STABLE_RECENCY_DAYS = 90        # recency within this -> stable rather than potential

# Recency thresholds in weeks: <= first -> score 3, <= second -> score 2, else 1.
RECENCY_WEEK_THRESHOLDS = (4, 12)

# Key: (R is high, F is high, M is high) where "high" means score 3.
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
SEGMENT_COLUMNS = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _relative_score(series):
    """Score 1-3 by relative rank: top third -> 3, middle third -> 2, bottom third -> 1."""
    ranks = series.astype(float).rank(pct=True, method="average")
    return np.select([ranks > 2 / 3, ranks > 1 / 3], [3, 2], default=1).astype(int)


def _stl_like_decompose(y, period=STL_PERIOD):
    """Simplified STL-style decomposition returning (trend, seasonal, residual) arrays."""
    n = len(y)
    if n == 0:
        return np.array([]), np.array([]), np.array([])
    if n < 3:
        return y.copy(), np.zeros(n), np.zeros(n)

    window = period if n >= 2 * period else 3
    trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()

    seasonal = np.zeros(n)
    if n >= 2 * period:
        detrended = y - trend
        positions = np.arange(n) % period
        pos_means = np.array(
            [detrended[positions == k].mean() for k in range(period)]
        )
        pos_means = pos_means - pos_means.mean()
        seasonal = pos_means[positions]

    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Loads simulated source tables and produces analytics-ready data."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data must be loaded with load_data() before processing.")

    # -------------------------------------------------- integration + cleansing
    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._ensure_loaded()

        stores = self.store_df.copy()
        brand = stores["brand_name"].astype("object")
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.mask(blank, DEFAULT_BRAND_NAME)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[
            stores["a_value_type"].isin(HIGH_VALUE_TYPES)
            & stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        ]

        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna() & sales["trans_date"].notna()]

        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])

        df = sales.merge(stores, on="store_key", how="inner")
        df = df.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening.
        df = df[(df["amount"] > 0) & (df["trans_date"] >= df["opening_date"])]

        # Deduplication: keep the latest record per composite key.
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        df = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return df.reset_index(drop=True)

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency, monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"].values,
                "recency": recency.values,
                "frequency": (agg["tx_count"] / months).round(4).values,
                "monetary": (agg["total_amount"] / months).round(2).values,
            }
        )
        return result.reset_index(drop=True)

    # ----------------------------------------------------- time-series decomposition
    def time_series_decomposition(self, df):
        """One row per store: trend slope, last seasonal value, last residual value."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = data.groupby(["store_id", "month"])["amount"].mean().reset_index()

        records = []
        for store_id, group in monthly.groupby("store_id"):
            series = group.set_index("month")["amount"].sort_index()
            full_index = pd.date_range(series.index.min(), series.index.max(), freq="MS")
            series = series.reindex(full_index).interpolate(limit_direction="both")
            y = series.to_numpy(dtype=float)

            trend, seasonal, residual = _stl_like_decompose(y, STL_PERIOD)
            if len(trend) >= 2:
                slope = float(np.polyfit(np.arange(len(trend)), trend, 1)[0])
            else:
                slope = 0.0

            records.append(
                {
                    "store_id": store_id,
                    "trend": round(slope, 4),
                    "seasonal": round(float(seasonal[-1]), 4),
                    "residual": round(float(residual[-1]), 4),
                }
            )
        return pd.DataFrame(records, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from RFM recency and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        trend_map = {}
        if decomp_df is not None and not decomp_df.empty:
            trend_map = dict(zip(decomp_df["store_id"], decomp_df["trend"]))

        trend = rfm_df["store_id"].map(trend_map).fillna(0.0).astype(float)
        recency = rfm_df["recency"].astype(float)
        tags = np.select(
            [trend > GROWTH_TREND_THRESHOLD, recency <= STABLE_RECENCY_DAYS],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame(
            {"store_id": rfm_df["store_id"].values, "value_tag": tags}
        )

    # ------------------------------------------------------------ segmentation
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the segment name to the RFM table."""
        df = rfm_df.copy()
        if df.empty:
            return pd.DataFrame(columns=SEGMENT_COLUMNS)

        weeks = df["recency"].astype(float) / 7.0
        low_w, mid_w = RECENCY_WEEK_THRESHOLDS
        df["R_score"] = np.select([weeks <= low_w, weeks <= mid_w], [3, 2], default=1).astype(int)
        df["F_score"] = _relative_score(df["frequency"])
        df["M_score"] = _relative_score(df["monetary"])

        segments = []
        for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"]):
            segments.append(SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))])
        df["segment"] = segments
        return df.reset_index(drop=True)

    # ------------------------------------------------------------ pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per integrated transaction."""
        base_df = self.data_integration()
        integrated_cols = list(base_df.columns)
        if base_df.empty:
            return pd.DataFrame(columns=integrated_cols + PROCESSED_EXTRA_COLUMNS)

        metric_input = base_df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        store_level = segmented[["store_id", "recency", "frequency", "monetary", "segment"]]
        store_level = store_level.merge(tags, on="store_id", how="left")

        result = base_df.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_text = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + date_text
        )
        return result.reset_index(drop=True)
