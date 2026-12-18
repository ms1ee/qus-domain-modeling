"""Data cleansing, feature engineering, RFM segmentation and STL-style decomposition."""
from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Integrates, cleanses and analyses high-value store transaction data."""

    DEFAULT_BRAND_NAME = "Unknown Brand"
    HIGH_VALUE_TYPE = "High Value"
    DETAIL_BASE_URL = "https://retail-brand-analytics.local/store-details"

    # Industry-style thresholds (configurable per instance).
    # Recency in days: <= high -> score 3, <= medium -> score 2, otherwise 1 (lower is better).
    RECENCY_THRESHOLDS = {"high": 30, "medium": 90}
    # Frequency in average monthly transactions: >= high -> 3, >= medium -> 2, otherwise 1.
    FREQUENCY_THRESHOLDS = {"high": 4.0, "medium": 2.0}
    # Monetary in average monthly amount: >= high -> 3, >= medium -> 2, otherwise 1.
    MONETARY_THRESHOLDS = {"high": 5000.0, "medium": 1000.0}

    # Key: (R is high, F is high, M is high); a dimension is high only at score 3.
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

    TREND_GROWTH_THRESHOLD = 0.01  # relative monthly trend slope
    STL_PERIOD = 12

    OUTPUT_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]

    def __init__(self, recency_thresholds=None, frequency_thresholds=None, monetary_thresholds=None):
        self.recency_thresholds = dict(self.RECENCY_THRESHOLDS)
        self.frequency_thresholds = dict(self.FREQUENCY_THRESHOLDS)
        self.monetary_thresholds = dict(self.MONETARY_THRESHOLDS)
        if recency_thresholds:
            self.recency_thresholds.update(recency_thresholds)
        if frequency_thresholds:
            self.frequency_thresholds.update(frequency_thresholds)
        if monetary_thresholds:
            self.monetary_thresholds.update(monetary_thresholds)

        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    def _fill_brand(self, series):
        values = series.astype(object)
        mask = values.isna() | (values.astype(str).str.strip() == "")
        return values.mask(mask, self.DEFAULT_BRAND_NAME)

    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables.

        Returns the high-value transaction rows with all joined columns.
        """
        self._ensure_loaded()

        # Store dimension cleansing and high-value filtering.
        stores = self.store_df.copy()
        stores = stores.dropna(subset=["store_key", "store_id"])
        stores["brand_name"] = self._fill_brand(stores["brand_name"])
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores = stores[stores["a_value_type"].str.lower() == self.HIGH_VALUE_TYPE.lower()].copy()
        stores["store_key"] = stores["store_key"].astype(str)
        stores["store_id"] = stores["store_id"].astype(str)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores.drop_duplicates(subset="store_key", keep="first")

        # Sales detail cleansing: missing values and outliers.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["store_key", "biz_id", "amount", "trans_date"])
        sales["store_key"] = sales["store_key"].astype(str)
        sales["biz_id"] = sales["biz_id"].astype(str)
        sales = sales[sales["amount"] > 0].copy()

        # Warehouse information.
        warehouses = self.warehouse_df.copy()
        warehouses = warehouses.dropna(subset=["biz_id"])
        warehouses["biz_id"] = warehouses["biz_id"].astype(str)
        warehouses = warehouses.drop_duplicates(subset="biz_id", keep="first")

        # Join store dimension with sales via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")
        # Remove transactions dated before the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]
        # Join with warehouse information via biz_id.
        merged = merged.merge(warehouses[["biz_id", "git_repo"]], on="biz_id", how="inner")

        # Deduplicate on composite key, keeping the latest record (trans_date descending).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    @staticmethod
    def _prepare_sales(df):
        work = df[["store_id", "trans_date", "amount"]].copy()
        work["trans_date"] = pd.to_datetime(work["trans_date"], errors="coerce")
        work["amount"] = pd.to_numeric(work["amount"], errors="coerce")
        work = work.dropna(subset=["store_id", "trans_date", "amount"])
        return work

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days since last transaction), frequency (avg monthly
        transactions) and monetary (avg monthly transaction amount)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        work = self._prepare_sales(df)
        if work.empty:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now())
        grouped = (
            work.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        recency = (now - grouped["last_date"]).dt.days.clip(lower=0)
        span_months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        frequency = grouped["tx_count"].astype(float) / span_months
        monetary = grouped["total_amount"].astype(float) / span_months

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.astype(int).values,
                "frequency": frequency.astype(float).values,
                "monetary": monetary.astype(float).values,
            },
            columns=columns,
        )

    @staticmethod
    def _smooth(values, window):
        return (
            pd.Series(values)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy(dtype=float)
        )

    @classmethod
    def _stl_decompose(cls, values, month_of_year):
        """STL-style decomposition (moving-average trend, seasonal by calendar month,
        iterative refinement). Returns (trend, seasonal, residual) as floats:
        trend = relative monthly slope of the trend component,
        seasonal and residual = latest-month values."""
        n = len(values)
        period = cls.STL_PERIOD
        if n < 2:
            return 0.0, 0.0, 0.0

        has_seasonality = n >= 2 * period
        window = period if has_seasonality else 3
        trend = cls._smooth(values, window)
        seasonal = np.zeros(n, dtype=float)

        if has_seasonality:
            for _ in range(2):
                detrended = values - trend
                pattern = np.zeros(period, dtype=float)
                for k in range(period):
                    mask = month_of_year == k
                    pattern[k] = detrended[mask].mean() if mask.any() else 0.0
                pattern -= pattern.mean()
                seasonal = pattern[month_of_year]
                deseasonalized = values - seasonal
                trend = cls._smooth(deseasonalized, period)
                trend = cls._smooth(trend, 3)

        residual = values - trend - seasonal
        x = np.arange(n, dtype=float)
        slope = float(np.polyfit(x, trend, 1)[0])
        level = float(np.mean(np.abs(values)))
        relative_slope = slope / level if level > 0 else 0.0
        return float(relative_slope), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's average monthly transaction amount."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        work = self._prepare_sales(df)
        if work.empty:
            return pd.DataFrame(columns=columns)

        work["month"] = work["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = work.groupby(["store_id", "month"])["amount"].mean().reset_index()

        records = []
        for store_id, group in monthly.groupby("store_id"):
            series = group.sort_values("month").set_index("month")["amount"]
            full_index = pd.date_range(series.index.min(), series.index.max(), freq="MS")
            values = (
                series.reindex(full_index)
                .interpolate(limit_direction="both")
                .to_numpy(dtype=float)
            )
            month_of_year = np.asarray(full_index.month) - 1
            trend, seasonal, residual = self._stl_decompose(values, month_of_year)
            records.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(records, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Value tag per store from RFM monetary level and STL trend component."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty and "trend" in decomp_df.columns:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
        base["trend"] = base["trend"].fillna(0.0).astype(float)
        base["monetary"] = base["monetary"].astype(float)

        median_monetary = base["monetary"].median()
        conditions = [
            (base["trend"] > self.TREND_GROWTH_THRESHOLD).to_numpy(),
            (base["monetary"] >= median_monetary).to_numpy(),
        ]
        choices = ["Growth High Value", "Stable High Value"]
        base["value_tag"] = np.select(conditions, choices, default="Potential High Value")
        return base[columns].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy()

        recency = pd.to_numeric(out["recency"], errors="coerce").fillna(np.inf).to_numpy(dtype=float)
        frequency = pd.to_numeric(out["frequency"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
        monetary = pd.to_numeric(out["monetary"], errors="coerce").fillna(0.0).to_numpy(dtype=float)

        rt = self.recency_thresholds
        ft = self.frequency_thresholds
        mt = self.monetary_thresholds

        r_score = np.select(
            [recency <= rt["high"], recency <= rt["medium"]], [3, 2], default=1
        ).astype(int)
        f_score = np.select(
            [frequency >= ft["high"], frequency >= ft["medium"]], [3, 2], default=1
        ).astype(int)
        m_score = np.select(
            [monetary >= mt["high"], monetary >= mt["medium"]], [3, 2], default=1
        ).astype(int)

        segments = []
        for r, f, m in zip(r_score, f_score, m_score):
            key = (bool(r == 3), bool(f == 3), bool(m == 3))
            segments.append(self.SEGMENT_MAP[key])

        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score
        out["segment"] = pd.Series(segments, index=out.index, dtype=object)
        return out

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; returns one row per high-value transaction."""
        integrated = self.data_integration()
        output_columns = list(integrated.columns) + self.OUTPUT_EXTRA_COLUMNS
        if integrated.empty:
            return pd.DataFrame(columns=output_columns)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)[["store_id", "segment"]]

        store_metrics = rfm.merge(segments, on="store_id", how="left").merge(
            tags, on="store_id", how="left"
        )
        result = integrated.merge(store_metrics, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_text = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            self.DETAIL_BASE_URL
            + "/"
            + result["store_id"].astype(str)
            + "?trans_date="
            + date_text
        )
        return result.reset_index(drop=True)
