"""Data cleansing, feature engineering, RFM segmentation and full pipeline."""
from __future__ import annotations

from datetime import datetime
from typing import Dict, Optional

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_GIT_REPO = "UNKNOWN"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
SEASONAL_PERIOD = 12
TREND_THRESHOLD = 0.02          # relative monthly growth threshold
STALE_RECENCY_DAYS = 90
DAYS_PER_MONTH = 30.0

# Configurable RFM industry thresholds.
#   recency_days: score 3 if days <= high, 2 if <= mid, else 1 (lower is better)
#   frequency:    score 3 if avg monthly tx >= high, 2 if >= mid, else 1
#   monetary:     score 3 if avg monthly amount >= high, 2 if >= mid, else 1
DEFAULT_RFM_THRESHOLDS = {
    "recency_days": {"high": 30, "mid": 90},
    "frequency": {"high": 0.5, "mid": 0.2},
    "monetary": {"high": 1500.0, "mid": 600.0},
}

# Keys are (R_high, F_high, M_high); a dimension is "high" only at score 3.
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
STORE_TABLE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_TABLE_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_TABLE_COLUMNS = ["biz_id", "git_repo"]


class DataProcessor:
    """Runs the analytics pipeline on loaded store, sales and warehouse tables."""

    def __init__(self, rfm_thresholds: Optional[Dict] = None) -> None:
        self.rfm_thresholds = self._merge_thresholds(rfm_thresholds)
        self.store_df: Optional[pd.DataFrame] = None
        self.sales_df: Optional[pd.DataFrame] = None
        self.warehouse_df: Optional[pd.DataFrame] = None

    @staticmethod
    def _merge_thresholds(custom: Optional[Dict]) -> Dict:
        merged = {k: dict(v) for k, v in DEFAULT_RFM_THRESHOLDS.items()}
        if custom:
            for key, value in custom.items():
                if key not in merged:
                    raise KeyError(f"Unknown RFM threshold group: {key}")
                merged[key].update(value)
        return merged

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(
        self,
        store_df: pd.DataFrame,
        sales_df: pd.DataFrame,
        warehouse_df: pd.DataFrame,
    ) -> None:
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self) -> None:
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data has not been loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    # Multi-table integration, cleansing and deduplication
    # ------------------------------------------------------------------
    def data_integration(self) -> pd.DataFrame:
        self._check_loaded()

        # Store dimension: fill missing brand names, keep high-value stores.
        store = self.store_df.copy()
        brand = store["brand_name"].astype("object")
        valid_brand = brand.notna() & (brand.astype(str).str.strip() != "")
        store["brand_name"] = brand.where(valid_brand, DEFAULT_BRAND_NAME)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        type_mask = store["a_value_type"].astype(str).str.strip() == HIGH_VALUE_TYPE
        domain_mask = store["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        store = store.loc[type_mask & domain_mask, STORE_TABLE_COLUMNS]

        # Sales detail: remove NULL amounts, non-positive amounts, bad dates.
        sales = self.sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales = sales[sales["amount"] > 0]
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce").dt.normalize()
        sales = sales.dropna(subset=["trans_date", "store_key"])
        sales = sales[SALES_TABLE_COLUMNS]

        # Link sales detail with store dimension via store_key.
        merged = sales.merge(store, on="store_key", how="inner")

        # Outlier filtering: transactions before the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Link with warehouse information via biz_id.
        warehouse = self.warehouse_df[WAREHOUSE_TABLE_COLUMNS].drop_duplicates(
            subset=["biz_id"], keep="first"
        )
        merged = merged.merge(warehouse, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(DEFAULT_GIT_REPO)

        # Deduplication on composite key, keeping latest trans_date.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        merged = merged.sort_values(DEDUP_KEYS, kind="mergesort").reset_index(drop=True)
        return merged

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = datetime.now()
        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = (span_days / DAYS_PER_MONTH).clip(lower=1.0)
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency.astype(int),
                "frequency": grouped["tx_count"] / months,
                "monetary": grouped["total_amount"] / months,
            },
            columns=RFM_COLUMNS,
        )
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Time-series decomposition (simplified STL-style)
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
            )
            values = monthly.to_numpy(dtype=float)
            trend_rel, seasonal_rel, residual_rel = self._stl_features(values)
            rows.append((store_id, trend_rel, seasonal_rel, residual_rel))

        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def _stl_features(self, values: np.ndarray):
        n = len(values)
        if n == 0:
            return 0.0, 0.0, 0.0
        mean_level = float(np.mean(values))
        if n < 2 or mean_level <= 0:
            return 0.0, 0.0, 0.0

        use_seasonal = n >= 2 * SEASONAL_PERIOD
        window = SEASONAL_PERIOD if use_seasonal else (3 if n >= 3 else 1)

        trend = self._centered_moving_average(values, window)
        seasonal = np.zeros(n)
        if use_seasonal:
            # Inner loop: alternate seasonal and trend estimation.
            for _ in range(2):
                seasonal = self._seasonal_component(values - trend, SEASONAL_PERIOD)
                trend = self._centered_moving_average(values - seasonal, window)

        residual = values - trend - seasonal
        slope = float(np.polyfit(np.arange(n), trend, 1)[0])
        trend_rel = slope / mean_level
        seasonal_rel = float(np.std(seasonal)) / mean_level
        residual_rel = float(np.std(residual)) / mean_level
        return float(trend_rel), float(seasonal_rel), float(residual_rel)

    @staticmethod
    def _centered_moving_average(values: np.ndarray, window: int) -> np.ndarray:
        if window <= 1:
            return values.astype(float).copy()
        return (
            pd.Series(values, dtype=float)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )

    @staticmethod
    def _seasonal_component(detrended: np.ndarray, period: int) -> np.ndarray:
        n = len(detrended)
        positions = np.arange(n) % period
        means = np.zeros(period)
        for p in range(period):
            mask = positions == p
            means[p] = float(np.mean(detrended[mask])) if np.any(mask) else 0.0
        means -= means.mean()
        return means[positions]

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(
        self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame
    ) -> pd.DataFrame:
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        decomp = decomp_df if decomp_df is not None else pd.DataFrame(columns=DECOMP_COLUMNS)
        merged = rfm_df[["store_id", "recency"]].merge(
            decomp[["store_id", "trend"]], on="store_id", how="left"
        )
        trend = pd.to_numeric(merged["trend"], errors="coerce").fillna(0.0)
        recency = pd.to_numeric(merged["recency"], errors="coerce").fillna(np.inf)

        conditions = [
            trend >= TREND_THRESHOLD,
            (trend <= -TREND_THRESHOLD) | (recency > STALE_RECENCY_DAYS),
        ]
        choices = ["Growth High Value", "Potential High Value"]
        merged["value_tag"] = np.select(conditions, choices, default="Stable High Value")
        return merged[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        out = rfm_df.copy() if rfm_df is not None else pd.DataFrame(columns=RFM_COLUMNS)
        out = out.reset_index(drop=True)
        th = self.rfm_thresholds

        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        recency = pd.to_numeric(out["recency"], errors="coerce").fillna(np.inf)
        frequency = pd.to_numeric(out["frequency"], errors="coerce").fillna(0.0)
        monetary = pd.to_numeric(out["monetary"], errors="coerce").fillna(0.0)

        r_bounds = th["recency_days"]
        f_bounds = th["frequency"]
        m_bounds = th["monetary"]

        out["R_score"] = np.select(
            [recency <= r_bounds["high"], recency <= r_bounds["mid"]], [3, 2], default=1
        ).astype(int)
        out["F_score"] = np.select(
            [frequency >= f_bounds["high"], frequency >= f_bounds["mid"]], [3, 2], default=1
        ).astype(int)
        out["M_score"] = np.select(
            [monetary >= m_bounds["high"], monetary >= m_bounds["mid"]], [3, 2], default=1
        ).astype(int)

        keys = zip(
            (out["R_score"] == 3).tolist(),
            (out["F_score"] == 3).tolist(),
            (out["M_score"] == 3).tolist(),
        )
        out["segment"] = [SEGMENT_MAP[k] for k in keys]
        return out

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self) -> pd.DataFrame:
        integrated = self.data_integration()
        base_columns = list(integrated.columns)
        final_columns = base_columns + ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]

        if integrated.empty:
            return pd.DataFrame(columns=final_columns)

        rfm = self.calculate_rfm_metrics(integrated[["store_id", "trans_date", "amount"]])
        decomp = self.time_series_decomposition(integrated[["store_id", "trans_date", "amount"]])
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        metrics = segmented[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = integrated.merge(metrics, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )

        result = result[final_columns]
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return result
