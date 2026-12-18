"""Data cleansing, feature engineering, RFM segmentation and high-value tagging."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPE = "High"
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_GIT_REPO = "unknown-repo"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

SEGMENT_ORDER = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

# Key: (recency_high, frequency_high, monetary_high); a dimension is "high" only at score 3.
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
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "biz_id", "amount"]
REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]


def _normalize_key(series):
    """Return a normalized copy used only for matching (string type, trimmed)."""
    return series.astype(str).str.strip()


class DataProcessor:
    """Runs the full cleansing, analysis and tagging pipeline."""

    # Configurable industry thresholds (scores: 3 = best tier).
    # Recency is measured in weeks since the last transaction (lower is better).
    RECENCY_WEEK_THRESHOLDS = {"high": 4.0, "medium": 12.0}
    # Frequency is average monthly transactions (higher is better).
    FREQUENCY_THRESHOLDS = {"medium": 1.0, "high": 3.0}
    # Monetary is average monthly transaction amount (higher is better).
    MONETARY_THRESHOLDS = {"medium": 100.0, "high": 500.0}

    ACTIVE_RECENCY_DAYS = 90
    ACTIVE_FREQUENCY = 1.0

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self._check_columns(store_df, REQUIRED_STORE_COLUMNS, "store_df")
        self._check_columns(sales_df, REQUIRED_SALES_COLUMNS, "sales_df")
        self._check_columns(warehouse_df, REQUIRED_WAREHOUSE_COLUMNS, "warehouse_df")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    @staticmethod
    def _check_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} is None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} is missing columns: {missing}")

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Multi-table join and store filtering
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """
        Join the loaded tables and apply the conditional store filters.

        - sales detail is linked to the store dimension via store_key (inner join);
        - sales detail is linked to warehouse information via biz_id (left join,
          so transactions are kept even when warehouse info is missing);
        - only high-value stores (a_value_type='High') in the target private
          domain types are retained.

        Column values are kept as loaded; cleansing is done in cleanse_data().
        """
        self._ensure_loaded()

        # Store dimension: conditional filter.
        stores = self.store_df.dropna(subset=["store_key"]).copy()
        stores["_store_join"] = _normalize_key(stores["store_key"])
        is_high = _normalize_key(stores["a_value_type"]) == HIGH_VALUE_TYPE
        is_domain = _normalize_key(stores["private_domain_type"]).isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        stores = stores[is_high & is_domain].copy()
        # The sales-side store_key is kept in the output.
        stores = stores.drop(columns=["store_key"])

        # Sales detail: only rows with usable join keys.
        sales = self.sales_df.dropna(subset=["store_key", "biz_id"]).copy()
        sales["_store_join"] = _normalize_key(sales["store_key"])
        sales["_biz_join"] = _normalize_key(sales["biz_id"])

        # Join sales with store dimension via store_key.
        merged = sales.merge(stores, on="_store_join", how="inner")

        # Link with warehouse information via biz_id.
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].dropna(subset=["biz_id"]).copy()
        warehouse["_biz_join"] = _normalize_key(warehouse["biz_id"])
        warehouse = warehouse.drop(columns=["biz_id"]).drop_duplicates(subset=["_biz_join"])
        merged = merged.merge(warehouse, on="_biz_join", how="left")

        merged = merged.drop(columns=["_store_join", "_biz_join"]).reset_index(drop=True)
        return merged

    # ------------------------------------------------------------------ #
    # Data cleansing and deduplication
    # ------------------------------------------------------------------ #
    def cleanse_data(self, df):
        """Fill missing values, remove invalid transactions and deduplicate."""
        data = df.copy()
        if data.empty:
            return data

        # Missing values.
        data["brand_name"] = data["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND_NAME)
        data["git_repo"] = data["git_repo"].fillna(DEFAULT_GIT_REPO)

        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        # Outliers: non-positive amounts and transactions before store opening.
        data = data[data["amount"] > 0]
        data = data[data["trans_date"] >= data["opening_date"]]

        # Deduplication: composite key, keep the first row sorted by trans_date descending.
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        data = data.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        return data

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            amount_sum=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["tx_count"].astype(float) / months
        agg["monetary"] = agg["amount_sum"].astype(float) / months
        return agg[columns].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """
        Decompose each store's monthly transaction amount series and return
        one row per store: store_id, trend, seasonal, residual (latest point).

        Note: a dependency-free STL-style additive decomposition is used:
        trend = centered moving average, seasonal = mean detrended value per
        position in the seasonal cycle, residual = remainder.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = (
                grp.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            )
            trend, seasonal, residual = self._stl_like_decompose(monthly.to_numpy(dtype=float))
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
    def _stl_like_decompose(values):
        """Return (trend, seasonal, residual) at the latest time point."""
        n = len(values)
        if n == 0:
            return 0.0, 0.0, 0.0
        series = pd.Series(values, dtype=float)
        if n < 4:
            trend = float(series.mean())
            residual = float(series.iloc[-1] - trend)
            return trend, 0.0, residual

        period = min(12, n // 2)
        trend_series = series.rolling(window=period, center=True, min_periods=1).mean()
        detrended = series - trend_series
        positions = np.arange(n) % period
        profile = detrended.groupby(positions).mean()
        profile = profile - profile.mean()
        seasonal_series = pd.Series(profile.reindex(positions).to_numpy(), dtype=float)
        residual_series = series - trend_series - seasonal_series

        return (
            float(trend_series.iloc[-1]),
            float(seasonal_series.iloc[-1]),
            float(residual_series.iloc[-1]),
        )

    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store: store_id, value_tag."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "recency", "frequency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        trend = merged["trend"].to_numpy(dtype=float)
        monetary = merged["monetary"].to_numpy(dtype=float)
        recency = merged["recency"].to_numpy(dtype=float)
        frequency = merged["frequency"].to_numpy(dtype=float)

        growth = trend >= monetary  # NaN comparisons evaluate to False
        stable = (recency <= self.ACTIVE_RECENCY_DAYS) & (frequency >= self.ACTIVE_FREQUENCY)
        merged["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[columns].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment to RFM metrics."""
        result = rfm_df.copy()

        recency_weeks = result["recency"].astype(float) / 7.0
        rt = self.RECENCY_WEEK_THRESHOLDS
        result["R_score"] = np.select(
            [recency_weeks <= rt["high"], recency_weeks <= rt["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        frequency = result["frequency"].astype(float)
        ft = self.FREQUENCY_THRESHOLDS
        result["F_score"] = np.select(
            [frequency >= ft["high"], frequency >= ft["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        monetary = result["monetary"].astype(float)
        mt = self.MONETARY_THRESHOLDS
        result["M_score"] = np.select(
            [monetary >= mt["high"], monetary >= mt["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        segments = []
        for r, f, m in zip(result["R_score"], result["F_score"], result["M_score"]):
            key = (r == 3, f == 3, m == 3)
            segments.append(SEGMENT_MAP[key])
        result["segment"] = segments
        return result

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; return one row per transaction."""
        integrated = self.data_integration()
        cleansed = self.cleanse_data(integrated)
        rfm_input = cleansed[["store_id", "trans_date", "amount"]]

        rfm_df = self.calculate_rfm_metrics(rfm_input)
        decomp_df = self.time_series_decomposition(rfm_input)
        tags_df = self.generate_value_tags(rfm_df, decomp_df)
        seg_df = self.rfm_segmentation(rfm_df)

        seg_cols = [
            "store_id",
            "recency",
            "frequency",
            "monetary",
            "R_score",
            "F_score",
            "M_score",
            "segment",
        ]
        result = cleansed.merge(seg_df[seg_cols], on="store_id", how="left")
        result = result.merge(tags_df, on="store_id", how="left")

        dates = pd.to_datetime(result["trans_date"]).dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + dates.astype(str)
        )

        result = result.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        return result
