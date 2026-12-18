"""Data integration, cleansing, RFM metrics, STL-style decomposition and segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPES = ("High Value", "High")
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"

SEGMENT_TYPES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

# Key: (R is high, F is high, M is high)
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
PROCESSED_COLUMNS = [
    "store_key",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "store_id",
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


class DataProcessor:
    """Runs the analytics pipeline over the loaded simulated tables."""

    # Configurable industry thresholds
    RFM_THRESHOLDS = {
        "recency_weeks_high": 4,     # R score 3 if weeks since last transaction <= 4
        "recency_weeks_mid": 12,     # R score 2 if <= 12, otherwise 1
        "frequency_high": 4,         # F score 3 if average monthly transactions >= 4
        "frequency_mid": 2,          # F score 2 if >= 2, otherwise 1
        "monetary_high": 10000.0,    # M score 3 if average monthly amount >= 10000
        "monetary_mid": 3000.0,      # M score 2 if >= 3000, otherwise 1
    }
    TREND_GROWTH_RATIO = 1.05
    TREND_STABLE_RATIO = 0.95
    SEASONAL_PERIOD = 12

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables and apply missing-value handling."""
        store = store_df.copy()
        sales = sales_df.copy()
        warehouse = warehouse_df.copy()

        self._require_columns(
            store,
            ["store_key", "store_id", "brand_name", "org_path",
             "private_domain_type", "a_value_type", "opening_date"],
            "store",
        )
        self._require_columns(sales, ["store_key", "store_id", "trans_date", "amount", "biz_id"], "sales")
        self._require_columns(warehouse, ["biz_id", "git_repo"], "warehouse")

        # Fill missing / empty brand names
        brand = store["brand_name"]
        invalid_brand = brand.isna() | (brand.astype(str).str.strip() == "")
        store["brand_name"] = brand.where(~invalid_brand, DEFAULT_BRAND_NAME)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        self._store_df = store.drop_duplicates(subset=["store_key"]).reset_index(drop=True)
        self._sales_df = sales.reset_index(drop=True)
        self._warehouse_df = warehouse.drop_duplicates(subset=["biz_id"]).reset_index(drop=True)

    def data_integration(self):
        """Join store, sales and warehouse tables and keep only target stores."""
        self._check_loaded()

        sales = self._sales_df.drop(columns=["store_id"], errors="ignore")
        joined = sales.merge(self._store_df, on="store_key", how="inner")
        joined = joined.merge(self._warehouse_df, on="biz_id", how="inner")

        mask = (
            joined["a_value_type"].isin(HIGH_VALUE_TYPES)
            & joined["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        )
        joined = joined[mask].reset_index(drop=True)
        return joined

    # ------------------------------------------------------------------ #
    # Cleansing
    # ------------------------------------------------------------------ #
    def _cleanse(self, df):
        """Remove NULL amounts, invalid amounts, pre-opening transactions and duplicates."""
        if df.empty:
            return df.copy()

        data = df.copy()
        data = data[data["amount"].notna()]
        data = data[data["amount"] > 0]
        data = data[data["trans_date"].notna() & data["opening_date"].notna()]
        data = data[data["trans_date"] >= data["opening_date"]]

        # Keep latest record per composite key (first row after sorting by trans_date desc)
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return data

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Compute per-store recency (days), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        agg = (
            data.groupby("store_id")
            .agg(
                last_date=("trans_date", "max"),
                first_date=("trans_date", "min"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now())
        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30).clip(lower=1)
        agg["frequency"] = (agg["txn_count"] / months).astype(float)
        agg["monetary"] = (agg["total_amount"] / months).astype(float)

        return agg[RFM_COLUMNS].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """Decompose each store's monthly amount into trend, seasonal and residual parts."""
        if df is None or df.empty:
            return pd.DataFrame(columns=["store_id", "trend", "seasonal", "residual"])

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        results = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.set_index("trans_date")["amount"].resample("MS").sum()
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_like_components(y, self.SEASONAL_PERIOD)
            results.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )

        return pd.DataFrame(results, columns=["store_id", "trend", "seasonal", "residual"])

    @staticmethod
    def _stl_like_components(y, period):
        """
        STL-style additive decomposition using only numpy/pandas.
        Trend: centered moving average; seasonal: mean detrended value per cycle position;
        residual: remainder. Returns the latest (trend, seasonal, residual) values.
        """
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n < 4:
            trend = float(np.mean(y))
            return trend, 0.0, float(y[-1] - trend)

        p = period if n >= 2 * period else max(2, n // 2)
        trend_series = (
            pd.Series(y).rolling(window=p, center=True, min_periods=1).mean().to_numpy()
        )
        detrended = y - trend_series
        idx = np.arange(n) % p
        seasonal_means = np.array([detrended[idx == k].mean() for k in range(p)])
        seasonal_means = seasonal_means - seasonal_means.mean()
        seasonal = seasonal_means[idx]
        residual = y - trend_series - seasonal

        return float(trend_series[-1]), float(seasonal[-1]), float(residual[-1])

    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag by comparing STL trend level with average monthly monetary value."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        monetary = merged["monetary"].astype(float)
        trend = merged["trend"].astype(float)
        ratio = np.where(monetary > 0, trend / monetary.where(monetary > 0), np.nan)

        conditions = [
            ratio >= self.TREND_GROWTH_RATIO,
            ratio >= self.TREND_STABLE_RATIO,
        ]
        choices = ["Growth High Value", "Stable High Value"]
        tags = np.select(conditions, choices, default="Potential High Value")

        return pd.DataFrame({"store_id": merged["store_id"], "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into 1-3 tiers and assign one of the 8 segment types."""
        df = rfm_df.copy()
        if df.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                df[col] = pd.Series(dtype=object)
            return df

        t = self.RFM_THRESHOLDS
        weeks = df["recency"].astype(float) / 7.0
        freq = df["frequency"].astype(float)
        mon = df["monetary"].astype(float)

        df["R_score"] = np.select(
            [weeks <= t["recency_weeks_high"], weeks <= t["recency_weeks_mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        df["F_score"] = np.select(
            [freq >= t["frequency_high"], freq >= t["frequency_mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        df["M_score"] = np.select(
            [mon >= t["monetary_high"], mon >= t["monetary_mid"]],
            [3, 2],
            default=1,
        ).astype(int)

        df["segment"] = [
            SEGMENT_MAP[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        return df

    # ------------------------------------------------------------------ #
    # Full pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per cleaned transaction."""
        self._check_loaded()

        joined = self.data_integration()
        clean = self._cleanse(joined)
        if clean.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        series_input = clean[["store_id", "trans_date", "amount"]]
        rfm_metrics = self.calculate_rfm_metrics(series_input)
        decomp = self.time_series_decomposition(series_input)
        tags = self.generate_value_tags(rfm_metrics, decomp)
        segmented = self.rfm_segmentation(rfm_metrics)[
            ["store_id", "recency", "frequency", "monetary", "segment"]
        ]

        result = clean.merge(segmented, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + date_str
        )

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        result = result.reset_index(drop=True)
        return result[PROCESSED_COLUMNS]

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    @staticmethod
    def _require_columns(df, columns, name):
        missing = [c for c in columns if c not in df.columns]
        if missing:
            raise ValueError(f"{name} table is missing columns: {missing}")
