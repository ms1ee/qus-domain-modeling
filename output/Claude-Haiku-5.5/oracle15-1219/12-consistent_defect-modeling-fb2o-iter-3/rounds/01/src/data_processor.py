"""Data cleansing, feature engineering, RFM segmentation and pipeline orchestration."""

import numpy as np
import pandas as pd
from datetime import datetime


class DataProcessor:
    """Processes loaded store/sales/warehouse tables into analytics-ready data."""

    HIGH_VALUE_TYPE = "High Value"
    VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
    DEFAULT_BRAND_NAME = "Unknown Brand"
    DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
    SEASONAL_PERIOD = 12
    DAYS_PER_MONTH = 30
    TREND_TOLERANCE = 0.02  # relative trend slope threshold for value tags

    # Configurable industry thresholds.
    # recency_weeks: (high_cutoff, medium_cutoff); recency <= high -> 3, <= medium -> 2, else 1
    # frequency / monetary: value >= high -> 3, >= medium -> 2, else 1
    RFM_THRESHOLDS = {
        "recency_weeks": (4, 12),
        "frequency": (4, 2),
        "monetary": (3000.0, 1000.0),
    }

    # Key: (R high, F high, M high) where "high" means score == 3.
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

    PROCESSED_COLUMNS = [
        "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
        "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
        "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
    ]

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Clean, filter, join and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: missing values and conditional filtering.
        stores = self._store_df.copy()
        stores["brand_name"] = stores["brand_name"].fillna(self.DEFAULT_BRAND_NAME)
        blank_mask = stores["brand_name"].astype(str).str.strip() == ""
        stores.loc[blank_mask, "brand_name"] = self.DEFAULT_BRAND_NAME
        stores = stores[
            (stores["a_value_type"] == self.HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(self.VALID_PRIVATE_DOMAIN_TYPES))
        ].copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])

        # Sales detail: missing values and outliers.
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]
        # store_id is taken from the store dimension to avoid duplicate columns.
        sales = sales.drop(columns=["store_id"], errors="ignore")

        # Join sales with stores via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Join with warehouse info via biz_id.
        warehouse = self._warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplication: keep latest record per composite key.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=self.DEDUP_KEYS, keep="first")

        return merged.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def _prepare_sales(self, df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["amount", "trans_date"])

    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency and monetary (monthly averages)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = datetime.now()
        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_months = (agg["last_date"] - agg["first_date"]).dt.days / self.DAYS_PER_MONTH
        months = span_months.clip(lower=1.0)

        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        agg["frequency"] = agg["txn_count"].astype(float) / months
        agg["monetary"] = agg["total_amount"].astype(float) / months
        return agg[columns].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Time series decomposition (STL-style, numpy/pandas only)
    # ------------------------------------------------------------------
    def _decompose(self, values):
        """Return (trend, seasonal, residual) arrays for a monthly series."""
        y = pd.Series(values, dtype=float)
        n = len(y)
        p = self.SEASONAL_PERIOD

        if n >= 2 * p:
            trend = y.rolling(p, center=True, min_periods=1).mean()
            detrended = y - trend
            positions = np.arange(n) % p
            season_means = detrended.groupby(positions).mean()
            season_means = season_means - season_means.mean()
            seasonal = season_means.reindex(positions).to_numpy(dtype=float)
            residual = (y - trend).to_numpy(dtype=float) - seasonal
            trend_arr = trend.to_numpy(dtype=float)
        elif n >= 3:
            window = min(n, max(3, n // 3))
            trend_arr = y.rolling(window, center=True, min_periods=1).mean().to_numpy(dtype=float)
            seasonal = np.zeros(n)
            residual = y.to_numpy(dtype=float) - trend_arr
        else:
            trend_arr = np.full(n, float(y.mean()))
            seasonal = np.zeros(n)
            residual = y.to_numpy(dtype=float) - trend_arr
        return trend_arr, seasonal, residual

    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual.

        trend: linear slope of the trend component (change of average monthly amount per month).
        seasonal / residual: components at the most recent month.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .mean()
            )
            monthly = monthly.interpolate(limit_direction="both").fillna(0.0)
            values = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._decompose(values)
            n = len(values)
            slope = float(np.polyfit(np.arange(n), trend, 1)[0]) if n >= 2 else 0.0
            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from RFM monetary and STL trend."""
        base = rfm_df[["store_id", "monetary"]].copy()
        trend_df = decomp_df[["store_id", "trend"]] if not decomp_df.empty else pd.DataFrame(
            {"store_id": [], "trend": []}
        )
        merged = base.merge(trend_df, on="store_id", how="left")
        trend = merged["trend"].fillna(0.0).to_numpy(dtype=float)
        monetary = merged["monetary"].to_numpy(dtype=float)
        relative_trend = np.divide(
            trend, monetary, out=np.zeros_like(trend), where=monetary > 0
        )
        tol = self.TREND_TOLERANCE
        tags = np.select(
            [relative_trend > tol, relative_trend < -tol],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy()

        recency_weeks = out["recency"].astype(float).to_numpy() / 7.0
        r_hi, r_mid = self.RFM_THRESHOLDS["recency_weeks"]
        out["R_score"] = np.select(
            [recency_weeks <= r_hi, recency_weeks <= r_mid], [3, 2], default=1
        ).astype(int)

        freq = out["frequency"].astype(float).to_numpy()
        f_hi, f_mid = self.RFM_THRESHOLDS["frequency"]
        out["F_score"] = np.select([freq >= f_hi, freq >= f_mid], [3, 2], default=1).astype(int)

        monetary = out["monetary"].astype(float).to_numpy()
        m_hi, m_mid = self.RFM_THRESHOLDS["monetary"]
        out["M_score"] = np.select(
            [monetary >= m_hi, monetary >= m_mid], [3, 2], default=1
        ).astype(int)

        out["segment"] = [
            self.SEGMENT_NAMES[(int(r == 3), int(f == 3), int(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=self.PROCESSED_COLUMNS)

        rfm = self.calculate_rfm_metrics(integrated)
        decomp = self.time_series_decomposition(integrated)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        store_info = segmented[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )

        result = integrated.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], date_str)
        ]
        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result
