"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

TARGET_VALUE_TYPE = "High Value"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Member Store", "Mini Program Store", "Community Store"]
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

TREND_GROWTH_THRESHOLD = 0.05   # relative trend change treated as growth / decline
ACTIVE_RECENCY_DAYS = 90        # recent enough to be considered active
DORMANT_RECENCY_DAYS = 180      # long inactive -> potential / at risk
STL_PERIOD = 12                 # seasonal period in months

REQUIRED_COLUMNS = {
    "store": [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
    ],
    "sales": ["trans_date", "store_key", "amount", "biz_id"],
    "warehouse": ["biz_id", "git_repo"],
}

RFM_SEGMENT_NAMES = {
    # (R is high, F is high, M is high)
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}

PROCESSED_COLUMNS = [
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


@dataclass
class ThresholdConfig:
    """Threshold configuration for one RFM dimension."""

    dimension: str
    high_threshold: float
    low_threshold: float
    lower_is_better: bool = False


def default_thresholds():
    """Industry-style default thresholds for the RFM dimensions."""
    return {
        "recency": ThresholdConfig("recency", 90.0, 180.0, lower_is_better=True),
        "frequency": ThresholdConfig("frequency", 1.0, 0.5),
        "monetary": ThresholdConfig("monetary", 500.0, 200.0),
    }


class DataProcessor:
    """Loads the source tables and runs the analytics pipeline."""

    def __init__(self, thresholds=None):
        self.thresholds = thresholds if thresholds is not None else default_thresholds()
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        """Store copies of the three source tables after validating their columns."""
        self._check_columns(store_df, REQUIRED_COLUMNS["store"], "store")
        self._check_columns(sales_df, REQUIRED_COLUMNS["sales"], "sales")
        self._check_columns(warehouse_df, REQUIRED_COLUMNS["warehouse"], "warehouse")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    @staticmethod
    def _check_columns(df, columns, name):
        missing = [c for c in columns if c not in df.columns]
        if missing:
            raise ValueError(f"{name} table is missing columns: {missing}")

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------- integration / cleansing
    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._ensure_loaded()

        # Store dimension: fill brand, parse dates, keep high-value relevant stores.
        store = self.store_df.copy()
        brand = store["brand_name"]
        empty_brand = brand.isna() | (brand.astype(str).str.strip() == "")
        store["brand_name"] = brand.where(~empty_brand, DEFAULT_BRAND_NAME)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce").dt.normalize()
        is_high = store["a_value_type"].astype(str).str.strip() == TARGET_VALUE_TYPE
        is_relevant = store["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES)
        store = store[is_high & is_relevant].drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: parse types and remove NULL amounts.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce").dt.normalize()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["biz_id"] = sales["biz_id"].astype(str)
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Warehouse information: one row per business group.
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].copy()
        warehouse["biz_id"] = warehouse["biz_id"].astype(str)
        warehouse = warehouse.drop_duplicates(subset=["biz_id"], keep="first")

        # Multi-table join: store <-> sales via store_key, sales <-> warehouse via biz_id.
        df = sales.merge(store, on="store_key", how="inner")
        df = df.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering.
        df = df[(df["amount"] > 0) & (df["trans_date"] >= df["opening_date"])]

        # Deduplication: keep the latest record per composite key.
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        df = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        df = df.reset_index(drop=True)
        return df

    # ------------------------------------------------------------ features
    @staticmethod
    def _prepare_sales(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce").dt.normalize()
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        return data.sort_values(["store_id", "trans_date"]).reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency (avg monthly transactions) and
        monetary (avg monthly transaction amount)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now())
        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        grouped["recency"] = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(int)
        grouped["frequency"] = grouped["txn_count"] / span_months
        grouped["monetary"] = grouped["total_amount"] / span_months
        return grouped[columns]

    @staticmethod
    def _stl_decompose(monthly):
        """STL-style decomposition of a monthly series.

        Returns (trend_growth, seasonal_last, residual_last):
          trend_growth  - relative change of the trend component over the series
          seasonal_last - seasonal component of the latest month
          residual_last - residual component of the latest month
        Uses a centered moving-average trend and a month-of-year seasonal profile
        when at least two full seasonal cycles exist; otherwise a linear trend.
        """
        values = monthly.to_numpy(dtype=float)
        n = len(values)
        if n < 2:
            return 0.0, 0.0, 0.0

        if n >= 2 * STL_PERIOD:
            trend = pd.Series(values).rolling(STL_PERIOD, center=True, min_periods=1).mean()
            trend = trend.rolling(2, min_periods=1).mean().to_numpy()
            detrended = pd.Series(values - trend)
            month_idx = monthly.index.month.to_numpy()
            profile = detrended.groupby(month_idx).mean()
            profile = profile - profile.mean()
            seasonal = np.nan_to_num(profile.reindex(month_idx).to_numpy(dtype=float))
        else:
            x = np.arange(n, dtype=float)
            slope, intercept = np.polyfit(x, values, 1)
            trend = intercept + slope * x
            seasonal = np.zeros(n)

        residual = values - trend - seasonal
        first, last = float(trend[0]), float(trend[-1])
        growth = (last - first) / abs(first) if abs(first) > 1e-9 else 0.0
        return float(growth), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """Per-store STL-style decomposition of the average monthly transaction amount."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.set_index("trans_date")["amount"].resample("MS").mean()
            monthly = monthly.interpolate(method="linear", limit_direction="both")
            trend, seasonal, residual = self._stl_decompose(monthly)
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
    def _tag(recency, trend):
        if trend > TREND_GROWTH_THRESHOLD and recency <= ACTIVE_RECENCY_DAYS:
            return "Growth High Value"
        if trend < -TREND_GROWTH_THRESHOLD or recency > DORMANT_RECENCY_DAYS:
            return "Potential High Value"
        return "Stable High Value"

    def generate_value_tags(self, rfm_df, decomp_df):
        """value_tag per store, combining RFM recency and STL trend."""
        if rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        decomp_part = decomp_df[["store_id", "trend"]] if not decomp_df.empty else pd.DataFrame(
            {"store_id": pd.Series(dtype=object), "trend": pd.Series(dtype=float)}
        )
        merged = rfm_df[["store_id", "recency"]].merge(decomp_part, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(0.0)
        tags = [self._tag(r, t) for r, t in zip(merged["recency"], merged["trend"])]
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # --------------------------------------------------------- segmentation
    @staticmethod
    def _score(value, cfg):
        if cfg.lower_is_better:
            if value <= cfg.high_threshold:
                return 3
            if value > cfg.low_threshold:
                return 1
            return 2
        if value >= cfg.high_threshold:
            return 3
        if value < cfg.low_threshold:
            return 1
        return 2

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3, 3 = best) and segment."""
        out = rfm_df.copy()
        out["R_score"] = [self._score(v, self.thresholds["recency"]) for v in out["recency"]]
        out["F_score"] = [self._score(v, self.thresholds["frequency"]) for v in out["frequency"]]
        out["M_score"] = [self._score(v, self.thresholds["monetary"]) for v in out["monetary"]]
        out["segment"] = [
            RFM_SEGMENT_NAMES[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ------------------------------------------------------------ pipeline
    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        feature_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(feature_input)
        decomp = self.time_series_decomposition(feature_input)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)[["store_id", "recency", "frequency", "monetary", "segment"]]
        store_info = segments.merge(tags, on="store_id", how="left")

        result = df.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "git://"
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/transactions/"
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
