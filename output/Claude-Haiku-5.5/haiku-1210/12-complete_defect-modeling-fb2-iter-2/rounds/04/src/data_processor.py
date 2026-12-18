"""Data cleansing, integration, feature engineering and RFM segmentation.

Pipeline:
  1. load_data            : keep copies of the store, sales and warehouse tables
  2. data_integration     : cleansing (missing values, outliers, deduplication),
                            high-value filtering and multi-table joins
  3. calculate_rfm_metrics: recency / frequency / monetary per store
  4. time_series_decomposition: STL-style trend / seasonal / residual per store
  5. generate_value_tags  : value_tag per store from RFM + trend
  6. rfm_segmentation     : R/F/M tiers and 8 customer segments
  7. process_all          : full pipeline, one row per transaction
"""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DETAIL_BASE_URL = "https://retail-ops.example.com/store-detail"
STL_SEASONAL_PERIOD = 12

# (R_high, F_high, M_high) -> segment name. A dimension counts as "high" only at score 3.
SEGMENT_MAP = {
    (3, 3, 3): "High-Value Customer",
    (1, 3, 3): "Important Retention Customer",
    (3, 1, 3): "Important Development Customer",
    (1, 1, 3): "Important Recovery Customer",
    (3, 3, 1): "General Value Customer",
    (1, 3, 1): "General Retained Customer",
    (3, 1, 1): "General Development Customer",
    (1, 1, 1): "General New Customer",
}

# Configurable industry-style thresholds.
DEFAULT_THRESHOLDS = {
    # Recency in days: <= first value -> score 3, <= second value -> score 2, else 1
    "recency_days": (90, 180),
    # Frequency / monetary tiers by percentile rank: > high -> 3, > low -> 2, else 1
    "frequency_quantiles": (0.33, 0.67),
    "monetary_quantiles": (0.33, 0.67),
    # value_tag rules: trend / monthly monetary ratio
    "growth_ratio": 1.1,
    "stable_ratio": 0.8,
}

RESULT_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _normalize_key(series):
    """Normalize join/key columns to trimmed strings (NaN stays missing)."""
    out = series.astype(object)
    mask = out.notna()
    out[mask] = out[mask].map(lambda v: str(v).strip())
    return out


class DataProcessor:
    """Cleanses, integrates and analyses high-value store sales data."""

    def __init__(self, thresholds=None):
        self.thresholds = dict(DEFAULT_THRESHOLDS)
        if thresholds:
            self.thresholds.update(thresholds)
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._integrated_df = None
        self._processed_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables."""
        required = {
            "store": (store_df, ["store_key", "store_id", "brand_name", "org_path",
                                  "private_domain_type", "a_value_type", "opening_date"]),
            "sales": (sales_df, ["trans_date", "store_key", "amount", "biz_id"]),
            "warehouse": (warehouse_df, ["biz_id", "git_repo"]),
        }
        for name, (frame, cols) in required.items():
            if frame is None:
                raise ValueError(f"{name} table is None")
            missing = [c for c in cols if c not in frame.columns]
            if missing:
                raise ValueError(f"{name} table is missing columns: {missing}")

        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()
        self._integrated_df = None
        self._processed_df = None

    # ------------------------------------------------------------------ #
    # Integration, cleansing and deduplication
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Cleanse, filter and join the loaded tables.

        Returns:
            DataFrame of high-value store transactions with all joined columns.
        """
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        # --- store dimension: missing brand names and high-value filter ---
        store = self._store_df.copy()
        store["store_key"] = _normalize_key(store["store_key"])
        store["store_id"] = _normalize_key(store["store_id"])
        store["brand_name"] = store["brand_name"].apply(
            lambda v: DEFAULT_BRAND_NAME if pd.isna(v) or str(v).strip() == "" else v
        )
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[store["a_value_type"].astype(str).str.strip() == HIGH_VALUE_TYPE]
        store = store.drop_duplicates(subset=["store_key"])

        # --- sales detail: missing values and outliers ---
        sales = self._sales_df.copy()
        sales["store_key"] = _normalize_key(sales["store_key"])
        sales["biz_id"] = _normalize_key(sales["biz_id"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key"])
        sales = sales[sales["amount"] > 0]

        # --- join store dimension on store_key (many sales per store) ---
        merged = sales.merge(store, on="store_key", how="inner", validate="m:1")

        # --- outlier: transaction earlier than store opening date ---
        before_open = merged["trans_date"] < merged["opening_date"]
        merged = merged[~before_open.fillna(False).astype(bool)]

        # --- deduplication on biz_id + trans_date + store_id, keep latest ---
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )

        # --- join warehouse information on biz_id (many sales per warehouse) ---
        warehouse = self._warehouse_df.copy()
        warehouse["biz_id"] = _normalize_key(warehouse["biz_id"])
        warehouse = warehouse.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="left", validate="m:1")

        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort")
        merged = merged.reset_index(drop=True)
        self._integrated_df = merged
        return merged.copy()

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Compute recency, frequency and monetary per store.

        Args:
            df: DataFrame with columns store_id, trans_date, amount.

        Returns:
            DataFrame with columns store_id, recency, frequency, monetary.
            recency: days from last transaction to now.
            frequency: transactions per month (average monthly transactions).
            monetary: amount per month (average monthly transaction amount).
        """
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])

        columns = ["store_id", "recency", "frequency", "monetary"]
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now())
        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - grouped["last_date"]).dt.days.astype(int)

        rfm = pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.values,
                "frequency": (grouped["txn_count"] / months).astype(float).values,
                "monetary": (grouped["total_amount"] / months).astype(float).values,
            }
        )
        return rfm[columns]

    # ------------------------------------------------------------------ #
    # Time-series decomposition (STL-style)
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount series.

        The monthly series is the total transaction amount per calendar month
        (gap months are filled with 0). Trend, seasonal and residual components
        are computed with an STL-style procedure (centred moving-average trend,
        cycle-subseries seasonal means) and the latest component values are
        returned per store.

        Args:
            df: DataFrame with columns store_id, trans_date, amount.

        Returns:
            DataFrame with columns store_id, trend, seasonal, residual.
        """
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])

        columns = ["store_id", "trend", "seasonal", "residual"]
        if data.empty:
            return pd.DataFrame(columns=columns)

        data["month"] = data["trans_date"].dt.to_period("M")
        monthly = data.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            series = series.droplevel(0)
            full_index = pd.period_range(series.index.min(), series.index.max(), freq="M")
            series = series.reindex(full_index, fill_value=0.0).astype(float)
            trend, seasonal, residual = self._stl_decompose(
                series.values, np.asarray(full_index.month)
            )
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )

        return pd.DataFrame(rows, columns=columns)

    @staticmethod
    def _stl_decompose(values, months):
        """Return the latest (trend, seasonal, residual) values of a monthly series."""
        n = len(values)
        if n == 0:
            return 0.0, 0.0, 0.0

        window = min(STL_SEASONAL_PERIOD, n)
        trend = (
            pd.Series(values)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .values
        )

        seasonal = np.zeros(n, dtype=float)
        if n >= 2 * STL_SEASONAL_PERIOD:
            detrended = values - trend
            month_means = pd.Series(detrended).groupby(months).mean()
            month_means = month_means - month_means.mean()
            seasonal = pd.Series(months).map(month_means).astype(float).values

        residual = values - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Generate value_tag per store from RFM monetary and STL trend.

        Args:
            rfm_df: output of calculate_rfm_metrics.
            decomp_df: output of time_series_decomposition.

        Returns:
            DataFrame with columns store_id, value_tag.
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        decomp_cols = decomp_df[["store_id", "trend"]] if (
            decomp_df is not None and not decomp_df.empty
        ) else pd.DataFrame({"store_id": [], "trend": []})

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_cols, on="store_id", how="left"
        )
        monetary = merged["monetary"].astype(float)
        trend = merged["trend"].astype(float)

        ratio = pd.Series(np.nan, index=merged.index, dtype=float)
        mask = monetary > 0
        ratio[mask] = trend[mask] / monetary[mask]

        growth = self.thresholds["growth_ratio"]
        stable = self.thresholds["stable_ratio"]
        tags = np.select(
            [ratio >= growth, ratio >= stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M tiers (1-3, 3 = best) and assign one of 8 segments.

        Args:
            rfm_df: DataFrame with store_id, recency, frequency, monetary.

        Returns:
            Copy of rfm_df with added columns R_score, F_score, M_score, segment.
        """
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        rec_low, rec_high = self.thresholds["recency_days"]
        recency = out["recency"].astype(float)
        out["R_score"] = np.select(
            [recency <= rec_low, recency <= rec_high], [3, 2], default=1
        ).astype(int)

        f_low, f_high = self.thresholds["frequency_quantiles"]
        out["F_score"] = self._quantile_score(out["frequency"], f_low, f_high)

        m_low, m_high = self.thresholds["monetary_quantiles"]
        out["M_score"] = self._quantile_score(out["monetary"], m_low, m_high)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (
                3 if r == 3 else 1,
                3 if f == 3 else 1,
                3 if m == 3 else 1,
            )
            segments.append(SEGMENT_MAP[key])
        out["segment"] = segments
        return out

    @staticmethod
    def _quantile_score(series, low, high):
        """Tier a series into 1-3 by percentile rank (3 = highest tier)."""
        pct = series.astype(float).rank(method="average", pct=True)
        return np.select([pct > high, pct > low], [3, 2], default=1).astype(int)

    # ------------------------------------------------------------------ #
    # Full pipeline
    # ------------------------------------------------------------------ #
    @staticmethod
    def _build_detail_link(store_key, store_id, biz_id, trans_date):
        """Copyable detail-page URL; trans_date is written as YYYY-MM-DD."""
        date_text = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
        return (
            f"{DETAIL_BASE_URL}?store_key={store_key}&store_id={store_id}"
            f"&biz_id={biz_id}&trans_date={date_text}"
        )

    def process_all(self):
        """Run the whole pipeline on the loaded data.

        Returns:
            DataFrame with one row per transaction: joined columns plus
            recency, frequency, monetary, segment, value_tag and detail_link.
        """
        integrated = self.data_integration()
        if integrated.empty:
            columns = list(integrated.columns) + [
                c for c in RESULT_EXTRA_COLUMNS if c not in integrated.columns
            ]
            self._processed_df = pd.DataFrame(columns=columns)
            return self._processed_df.copy()

        metric_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        rfm_cols = segmented[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = integrated.merge(rfm_cols, on="store_id", how="left", validate="m:1")
        result = result.merge(tags, on="store_id", how="left", validate="m:1")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self._build_detail_link(k, s, b, d)
            for k, s, b, d in zip(
                result["store_key"],
                result["store_id"],
                result["biz_id"],
                result["trans_date"],
            )
        ]

        result = result.reset_index(drop=True)
        self._processed_df = result
        return result.copy()
