"""Data integration, cleansing, RFM analysis, STL-style decomposition and
value-tag generation for high-value retail stores."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# (R_high, F_high, M_high) -> segment name; "high" means score 3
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

RESULT_COLUMNS = [
    "biz_id", "store_key", "store_id", "brand_name", "org_path",
    "private_domain_type", "a_value_type", "opening_date", "trans_date",
    "amount", "git_repo", "recency", "frequency", "monetary",
    "segment", "value_tag", "detail_link",
]


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    # Configurable industry thresholds
    # Recency (days since last transaction): <=30 -> 3, <=90 -> 2, else 1
    RECENCY_THRESHOLDS = (30, 90)
    # Frequency (average monthly transactions): >=2 -> 3, >=1 -> 2, else 1
    FREQUENCY_THRESHOLDS = (1.0, 2.0)
    # Monetary (average monthly amount): >=3000 -> 3, >=1000 -> 2, else 1
    MONETARY_THRESHOLDS = (1000.0, 3000.0)
    STL_PERIOD = 12

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None

    # ------------------------------------------------------------------ #
    # loading / integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.integrated_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._check_loaded()

        # --- store dimension: fill brand, keep high-value + target domains
        stores = self.store_df.copy()
        brand = stores["brand_name"]
        valid_brand = brand.notna() & brand.astype(str).str.strip().ne("")
        stores["brand_name"] = brand.where(valid_brand, DEFAULT_BRAND_NAME)
        mask = (stores["a_value_type"] == HIGH_VALUE_TYPE) & \
               stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        stores = stores[mask].copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])

        # --- sales detail: drop NULL amounts
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])

        # --- join store dimension via store_key
        merged = sales.merge(stores, on="store_key", how="inner")

        # --- join warehouse information via biz_id
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates("biz_id")
        merged = merged.merge(warehouse, on="biz_id", how="left")

        # --- outlier filtering
        merged = merged[
            merged["trans_date"].notna()
            & (merged["amount"] > 0)
            & (merged["trans_date"] >= merged["opening_date"])
        ]

        # --- deduplication on composite key, keep latest trans_date
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort")
        merged = merged.reset_index(drop=True)

        self.integrated_df = merged
        return merged

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency and monetary metrics."""
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])

        now = pd.Timestamp(datetime.now())
        rows = []
        for store_id, g in data.groupby("store_id"):
            first = g["trans_date"].min()
            last = g["trans_date"].max()
            recency = max(0, (now - last).days)
            months = max(1.0, (last - first).days / 30.0)
            frequency = len(g) / months
            monetary = float(g["amount"].sum()) / months
            rows.append({
                "store_id": store_id,
                "recency": float(recency),
                "frequency": float(frequency),
                "monetary": float(monetary),
            })
        return pd.DataFrame(rows, columns=["store_id", "recency", "frequency", "monetary"])

    # ------------------------------------------------------------------ #
    # time-series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """Decompose each store's monthly average transaction amount.

        A lightweight STL-style decomposition (centered moving-average trend,
        seasonal means by calendar position, remainder as residual) is used,
        since only pandas and numpy are available. The latest component
        values are returned per store.
        """
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])

        rows = []
        for store_id, g in data.groupby("store_id"):
            series = g.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").mean()
            monthly = monthly.interpolate(limit_direction="both").fillna(0.0)
            values = monthly.to_numpy(dtype=float)

            trend, seasonal, residual = self._stl_components(values, self.STL_PERIOD)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=["store_id", "trend", "seasonal", "residual"])

    @staticmethod
    def _stl_components(y, period):
        n = len(y)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty

        if n < 2 * period:
            window = min(3, n)
            trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()
            seasonal = np.zeros(n)
        else:
            trend = pd.Series(y).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
            detrended = y - trend
            positions = np.arange(n) % period
            pattern = np.array([
                np.nanmean(detrended[positions == k]) if np.any(positions == k) else 0.0
                for k in range(period)
            ])
            pattern = np.nan_to_num(pattern)
            pattern = pattern - pattern.mean()
            seasonal = pattern[positions]

        residual = y - trend - seasonal
        return trend, seasonal, residual

    # ------------------------------------------------------------------ #
    # value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from RFM recency and STL trend."""
        merged = rfm_df[["store_id", "recency"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        recent_limit = self.RECENCY_THRESHOLDS[1]
        median_trend = merged["trend"].median()
        is_recent = merged["recency"] <= recent_limit
        is_trend_up = merged["trend"] >= median_trend

        merged["value_tag"] = np.select(
            [is_recent & is_trend_up, is_recent & ~is_trend_up],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[["store_id", "value_tag"]].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Add R/F/M scores (1-3) and the 8-way customer segment."""
        out = rfm_df.copy()
        r1, r2 = self.RECENCY_THRESHOLDS
        f1, f2 = self.FREQUENCY_THRESHOLDS
        m1, m2 = self.MONETARY_THRESHOLDS

        recency = out["recency"].to_numpy(dtype=float)
        frequency = out["frequency"].to_numpy(dtype=float)
        monetary = out["monetary"].to_numpy(dtype=float)

        out["R_score"] = np.where(recency <= r1, 3, np.where(recency <= r2, 2, 1)).astype(int)
        out["F_score"] = np.where(frequency >= f2, 3, np.where(frequency >= f1, 2, 1)).astype(int)
        out["M_score"] = np.where(monetary >= m2, 3, np.where(monetary >= m1, 2, 1)).astype(int)

        segments = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = pd.Series(segments, index=out.index, dtype=object)
        return out

    # ------------------------------------------------------------------ #
    # full pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        integrated = self.data_integration()

        rfm = self.calculate_rfm_metrics(integrated)
        decomp = self.time_series_decomposition(integrated)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[["store_id", "segment"]]

        metrics = rfm.merge(seg, on="store_id", how="left")
        metrics = metrics.merge(tags, on="store_id", how="left")

        result = integrated.merge(metrics, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        repo = result["git_repo"].fillna("unknown").astype(str)
        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://" + repo
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + dates.astype(str)
        )

        result = result[[c for c in RESULT_COLUMNS if c in result.columns]]
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return result.reset_index(drop=True)
