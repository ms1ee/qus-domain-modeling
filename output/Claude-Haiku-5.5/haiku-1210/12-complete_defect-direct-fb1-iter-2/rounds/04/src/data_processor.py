"""Data integration, cleansing, feature engineering and RFM segmentation."""

import numpy as np
import pandas as pd
from datetime import datetime


DEFAULT_BRAND = "Unknown Brand"
HIGH_VALUE_TYPE = "High Value"
DETAIL_LINK_BASE = "https://retail-analytics.example.com/simulated/store-details"

# Configurable thresholds (industry-style tiers).
# recency:   days since last transaction; <= low -> 3, <= high -> 2, else 1 (lower is better)
# frequency: average monthly transactions; >= high -> 3, >= low -> 2, else 1
# monetary:  average monthly transaction amount; >= high -> 3, >= low -> 2, else 1
DEFAULT_RFM_THRESHOLDS = {
    "recency": (30, 90),
    "frequency": (1.0, 3.0),
    "monetary": (1000.0, 3000.0),
}

# Relative trend band (trend slope / average monthly amount) treated as stable
DEFAULT_TREND_BAND = 0.05

# (R high, F high, M high) -> segment name; "high" means score == 3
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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_COLUMNS = [
    "store_id",
    "recency",
    "frequency",
    "monetary",
    "R_score",
    "F_score",
    "M_score",
    "segment",
]
PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "R_score",
    "F_score",
    "M_score",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Runs the full analytics pipeline on loaded simulated tables."""

    def __init__(self, rfm_thresholds=None, trend_band=DEFAULT_TREND_BAND):
        self.rfm_thresholds = {k: tuple(v) for k, v in DEFAULT_RFM_THRESHOLDS.items()}
        if rfm_thresholds:
            for key, value in rfm_thresholds.items():
                self.rfm_thresholds[key] = tuple(value)
        self.trend_band = float(trend_band)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = (
            warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        )

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data must be loaded with load_data() first.")

    # ------------------------------------------------------------------
    # Integration (join + high-value filter only)
    # ------------------------------------------------------------------
    @staticmethod
    def _drop_overlapping(frame, reference_columns, keep=()):
        drop_cols = [
            c for c in frame.columns if c in reference_columns and c not in keep
        ]
        return frame.drop(columns=drop_cols)

    def _clean_store_table(self):
        stores = self.store_df.copy()
        if "brand_name" not in stores.columns:
            stores["brand_name"] = None
        brand = stores["brand_name"].astype(object)
        is_missing = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.mask(is_missing, DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[
            stores["a_value_type"].astype(str).str.strip() == HIGH_VALUE_TYPE
        ]
        stores = stores.drop_duplicates(subset=["store_key"])
        return stores

    def data_integration(self):
        """Join and filter the loaded tables (high-value stores only).

        Returns all columns of the joined rows. Cleansing is performed by
        process_all().
        """
        self._require_loaded()

        stores = self._clean_store_table()

        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = self._drop_overlapping(sales, stores.columns, keep=("store_key",))

        # Link store dimension and sales detail via store_key (high-value only)
        merged = sales.merge(stores, on="store_key", how="inner")

        # Link sales detail with warehouse information via biz_id
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        warehouse = self._drop_overlapping(warehouse, merged.columns, keep=("biz_id",))
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Cleansing (missing values, outliers, deduplication)
    # ------------------------------------------------------------------
    def _cleanse(self, df):
        if df.empty:
            return df

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        # Missing value handling: remove NULL amounts
        data = data.dropna(subset=["amount"])
        data = data.dropna(subset=["trans_date", "store_id"])

        # Outlier filtering: amount <= 0 or transaction before opening date
        before_opening = data["opening_date"].notna() & (
            data["trans_date"] < data["opening_date"]
        )
        data = data[(data["amount"] > 0) & (~before_opening)]

        # Deduplication on biz_id + trans_date + store_id, keep latest (desc sort, first row)
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )

        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return data.reset_index(drop=True)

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
        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("trans_date", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30).clip(
            lower=1.0
        )
        recency = (now - grouped["last_date"]).dt.days.astype(float)
        frequency = grouped["txn_count"].astype(float) / months
        monetary = grouped["total_amount"].astype(float) / months

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency,
                "frequency": frequency,
                "monetary": monetary,
            },
            columns=RFM_COLUMNS,
        )

    # ------------------------------------------------------------------
    # Time-series decomposition (STL-style, pandas/numpy only)
    # ------------------------------------------------------------------
    @staticmethod
    def _decompose_series(values, month_numbers):
        """Return (trend_slope, seasonal_strength, residual_spread).

        trend_slope: per-month slope of the smoothed trend component
                     (positive = growing).
        seasonal:    standard deviation of the seasonal component.
        residual:    standard deviation of the residual component.
        """
        n = len(values)
        if n < 2:
            return 0.0, 0.0, 0.0

        window = 12 if n >= 24 else max(2, n // 2)
        series = pd.Series(values, dtype=float)
        trend = series.rolling(window=window, center=True, min_periods=1).mean().to_numpy()

        detrended = values - trend
        seasonal = np.zeros(n)
        if n >= 12:
            month_arr = np.asarray(month_numbers)
            month_means = pd.Series(detrended).groupby(month_arr).mean()
            raw = np.array(
                [float(month_means.get(m, 0.0)) for m in month_arr], dtype=float
            )
            seasonal = raw - raw.mean()

        residual = values - trend - seasonal
        slope = float(np.polyfit(np.arange(n), trend, 1)[0])
        return slope, float(np.std(seasonal)), float(np.std(residual))

    def time_series_decomposition(self, df):
        """Return one row per store: store_id, trend, seasonal, residual."""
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
        for store_id, sub in data.groupby("store_id"):
            monthly = sub.groupby("month")["amount"].sum()
            idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            values = monthly.reindex(idx, fill_value=0.0).astype(float).to_numpy()
            trend, seasonal, residual = self._decompose_series(values, idx.month)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store: store_id, value_tag.

        Tags are restricted to the three PRD-defined values:
        "Growth High Value", "Stable High Value", "Potential High Value".
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        if decomp_df is None or decomp_df.empty:
            decomp_part = pd.DataFrame({"store_id": [], "trend": []})
        else:
            decomp_part = decomp_df[["store_id", "trend"]]

        merged = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_part, on="store_id", how="left"
        )
        trend = merged["trend"].fillna(0.0).astype(float)
        monetary = merged["monetary"].astype(float)

        denom = monetary.where(monetary > 0)
        relative_trend = (trend / denom).fillna(0.0)
        band = self.trend_band

        conditions = [
            relative_trend > band,
            relative_trend < -band,
        ]
        choices = [
            "Growth High Value",
            "Potential High Value",
        ]
        tags = np.select(conditions, choices, default="Stable High Value")

        return pd.DataFrame({"store_id": merged["store_id"], "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        r_low, r_high = self.rfm_thresholds["recency"]
        f_low, f_high = self.rfm_thresholds["frequency"]
        m_low, m_high = self.rfm_thresholds["monetary"]

        recency = out["recency"].astype(float).to_numpy()
        frequency = out["frequency"].astype(float).to_numpy()
        monetary = out["monetary"].astype(float).to_numpy()

        out["R_score"] = np.where(
            recency <= r_low, 3, np.where(recency <= r_high, 2, 1)
        ).astype(int)
        out["F_score"] = np.where(
            frequency >= f_high, 3, np.where(frequency >= f_low, 2, 1)
        ).astype(int)
        out["M_score"] = np.where(
            monetary >= m_high, 3, np.where(monetary >= m_low, 2, 1)
        ).astype(int)

        segments = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = segments
        return out

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        joined = self.data_integration()
        df = self._cleanse(joined)
        base_columns = list(joined.columns)
        output_columns = base_columns + [
            c for c in PROCESSED_EXTRA_COLUMNS if c not in base_columns
        ]

        if df.empty:
            return pd.DataFrame(columns=output_columns)

        rfm_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)

        store_info = segments[SEGMENT_COLUMNS]
        result = df.merge(store_info, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + "?store_id="
            + result["store_id"].astype(str)
            + "&trans_date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        result = result.reset_index(drop=True)
        return result[output_columns]
