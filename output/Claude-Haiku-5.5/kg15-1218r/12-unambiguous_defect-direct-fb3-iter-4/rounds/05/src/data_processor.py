"""Data cleansing, feature engineering, RFM segmentation and value tagging."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd


RELEVANT_PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat"]

# Configurable industry-style thresholds.
#   recency:   days since last transaction, lower is better (score 3 if <= high)
#   frequency: average monthly transactions, higher is better
#   monetary:  average monthly transaction amount, higher is better
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 60.0, "mid": 180.0},
    "frequency": {"high": 0.5, "mid": 0.2},
    "monetary": {"high": 1000.0, "mid": 500.0},
}

# Keys are (R high, F high, M high); a dimension is "high" only at score 3.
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
OUTPUT_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_key",
    "amount",
    "store_id",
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

_DIMENSION_ALIASES = {
    "recency": "recency",
    "r": "recency",
    "frequency": "frequency",
    "f": "frequency",
    "monetary": "monetary",
    "m": "monetary",
}

_LEVEL_ALIASES = {
    "high": "high",
    "3": "high",
    "mid": "mid",
    "medium": "mid",
    "2": "mid",
}


class DataProcessor:
    """Runs integration, cleansing, feature engineering and segmentation."""

    def __init__(self, rfm_thresholds=None, relevant_types=None):
        self.rfm_thresholds = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        self._apply_thresholds(rfm_thresholds)

        if relevant_types is None:
            self.relevant_types = list(RELEVANT_PRIVATE_DOMAIN_TYPES)
        elif isinstance(relevant_types, str):
            self.relevant_types = [relevant_types]
        else:
            self.relevant_types = list(relevant_types)

        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    def _apply_thresholds(self, config):
        """Merge user thresholds. Accepts nested dicts, flat keys ("recency_high")
        and scalar values (interpreted as the 'high' cut-off)."""
        if not config:
            return
        for raw_key, value in dict(config).items():
            key = str(raw_key).strip().lower()
            if isinstance(value, dict):
                dim = _DIMENSION_ALIASES.get(key)
                if dim is None:
                    continue
                for level, level_value in value.items():
                    level_key = _LEVEL_ALIASES.get(str(level).strip().lower())
                    if level_key is not None:
                        self.rfm_thresholds[dim][level_key] = float(level_value)
                continue

            parts = key.replace("-", "_").split("_")
            dim = _DIMENSION_ALIASES.get(parts[0])
            if dim is None:
                continue
            level_key = _LEVEL_ALIASES.get(parts[1]) if len(parts) > 1 else "high"
            if level_key is None:
                level_key = "high"
            try:
                self.rfm_thresholds[dim][level_key] = float(value)
            except (TypeError, ValueError):
                continue

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    @staticmethod
    def _join_key(series):
        return series.astype(str).str.strip()

    def data_integration(self):
        """Join, cleanse, deduplicate and filter the loaded tables."""
        self._check_loaded()

        # Store dimension: fill missing brands and keep relevant high-value stores.
        store = self.store_df.copy()
        store["brand_name"] = store["brand_name"].replace("", np.nan).fillna("Unknown Brand")
        store["opening_date"] = pd.to_datetime(store["opening_date"])
        store = store[
            (store["a_value_type"] == "High Value")
            & (store["private_domain_type"].isin(self.relevant_types))
        ]
        store = store.drop_duplicates(subset=["store_key"], keep="first").copy()
        store["_store_join"] = self._join_key(store["store_key"])
        store = store.drop(columns=["store_key"])

        # Sales detail: drop NULL amounts.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"]).copy()
        sales["_store_join"] = self._join_key(sales["store_key"])

        # Warehouse: one row per business group so the biz_id join is many-to-one.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"], keep="first").copy()
        warehouse["_biz_join"] = self._join_key(warehouse["biz_id"])
        warehouse = warehouse.drop(columns=["biz_id"])
        sales["_biz_join"] = self._join_key(sales["biz_id"])

        # Multi-table join: store_key (store <-> sales), biz_id (sales <-> warehouse).
        df = sales.merge(store, on="_store_join", how="inner")
        df = df.merge(warehouse, on="_biz_join", how="inner")
        df = df.drop(columns=["_store_join", "_biz_join"])

        # Outlier removal: non-positive amounts or transactions before opening.
        df = df[df["amount"] > 0]
        df = df[df["trans_date"] >= df["opening_date"]]

        # Deduplication on (biz_id, trans_date, store_id), keeping the latest record
        # (first row after sorting by trans_date descending).
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        df = df.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return df

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency and monetary (monthly)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        result = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now())
        recency = (now - result["last_date"]).dt.days.clip(lower=0)

        span_days = (result["last_date"] - result["first_date"]).dt.days.to_numpy(dtype=float)
        months = np.maximum(span_days / 30.0, 1.0)

        out = pd.DataFrame(
            {
                "store_id": result["store_id"],
                "recency": recency.astype(float),
                "frequency": result["tx_count"].to_numpy(dtype=float) / months,
                "monetary": result["total_amount"].to_numpy(dtype=float) / months,
            }
        )
        return out[RFM_COLUMNS].reset_index(drop=True)

    @staticmethod
    def _rolling_mean(values, window):
        return (
            pd.Series(values)
            .rolling(window=max(1, int(window)), center=True, min_periods=1)
            .mean()
            .to_numpy(dtype=float)
        )

    @classmethod
    def _stl_like_decomposition(cls, values):
        """Simplified STL-style decomposition (loess-like smoothing + seasonal averaging).

        Returns (trend, seasonal, residual) at the latest time point.
        """
        y = np.asarray(values, dtype=float)
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n < 4:
            trend = float(y.mean())
            return trend, 0.0, float(y[-1] - trend)

        period = 12 if n >= 24 else max(2, n // 2)
        seasonal = np.zeros(n)
        trend = y.copy()
        positions = np.arange(n) % period

        for _ in range(2):
            deseasonalized = y - seasonal
            trend = cls._rolling_mean(deseasonalized, period)
            trend = cls._rolling_mean(trend, 3)
            detrended = y - trend
            seasonal_means = np.array(
                [
                    detrended[positions == k].mean() if np.any(positions == k) else 0.0
                    for k in range(period)
                ]
            )
            seasonal_means -= seasonal_means.mean()
            seasonal = seasonal_means[positions]

        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """Per store: STL-style trend, seasonal and residual of monthly average amount."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        records = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .mean()
                .interpolate(limit_direction="both")
            )
            values = monthly.to_numpy(dtype=float)
            values = values[~np.isnan(values)]
            if len(values) == 0:
                continue
            trend, seasonal, residual = self._stl_like_decomposition(values)
            records.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(records, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag built from RFM metrics and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
        else:
            trend_df = pd.DataFrame({"store_id": [], "trend": []})

        merged = rfm_df[["store_id", "frequency", "monetary"]].merge(
            trend_df, on="store_id", how="left"
        )
        merged["trend"] = merged["trend"].fillna(0.0)

        median_trend = merged["trend"].median()
        median_monetary = merged["monetary"].median()
        median_frequency = merged["frequency"].median()

        growth = (merged["trend"] >= median_trend) & (merged["monetary"] >= median_monetary)
        stable = (merged["monetary"] >= median_monetary) | (merged["frequency"] >= median_frequency)

        merged["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[TAG_COLUMNS].reset_index(drop=True)

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and the 8-way segment label."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        t = self.rfm_thresholds
        recency = out["recency"].astype(float)
        frequency = out["frequency"].astype(float)
        monetary = out["monetary"].astype(float)

        out["R_score"] = np.where(
            recency <= t["recency"]["high"],
            3,
            np.where(recency <= t["recency"]["mid"], 2, 1),
        )
        out["F_score"] = np.where(
            frequency >= t["frequency"]["high"],
            3,
            np.where(frequency >= t["frequency"]["mid"], 2, 1),
        )
        out["M_score"] = np.where(
            monetary >= t["monetary"]["high"],
            3,
            np.where(monetary >= t["monetary"]["mid"], 2, 1),
        )

        keys = list(
            zip(
                (out["R_score"] == 3).tolist(),
                (out["F_score"] == 3).tolist(),
                (out["M_score"] == 3).tolist(),
            )
        )
        out["segment"] = [SEGMENT_MAP[k] for k in keys]
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        df = self.data_integration()
        if df.empty:
            self.processed_df = pd.DataFrame(columns=OUTPUT_COLUMNS)
            return self.processed_df.copy()

        df = df.copy()
        df["trans_date"] = pd.to_datetime(df["trans_date"])

        metric_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        store_info = segmented.merge(tags, on="store_id", how="left")
        store_info = store_info[["store_id", "recency", "frequency", "monetary", "segment", "value_tag"]]

        result = df.merge(store_info, on="store_id", how="left")
        result["detail_link"] = (
            "git://"
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "?trans_date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result.reset_index(drop=True)
        self.processed_df = result
        return result.copy()
