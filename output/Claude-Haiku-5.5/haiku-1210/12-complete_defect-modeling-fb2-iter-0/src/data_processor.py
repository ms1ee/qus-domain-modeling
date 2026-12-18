"""Data cleansing, integration, feature engineering and RFM segmentation.

Pipeline (see PRD sections 2.1 - 2.4):
  1. Multi-table join: store dimension <-> sales detail (store_key),
     sales detail <-> warehouse (biz_id).
  2. Filter stores to a_value_type == 'High Value'.
  3. Cleansing: fill empty brand names, drop NULL amounts, remove amount <= 0
     and transactions dated before the store opening date.
  4. Deduplication on (biz_id, trans_date, store_id), keeping the latest record.
  5. RFM metrics, STL-style decomposition of monthly amounts, value tags,
     RFM segmentation and segment statistics.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from urllib.parse import urlencode

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DETAIL_LINK_BASE = "https://simdata.example.com/store-detail"

SEGMENT_MAP = {
    # (R is high, F is high, M is high) -> segment name
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}

INTEGRATED_COLUMNS = [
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
]

PROCESSED_COLUMNS = INTEGRATED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_STAT_COLUMNS = [
    "segment",
    "store_count",
    "store_count_proportion",
    "amount",
    "amount_contribution_proportion",
]


class DataProcessor:
    """Loads simulated tables and produces the analytics result."""

    DEFAULT_THRESHOLDS = {
        # Recency in days since the last transaction: lower is better.
        "recency_days": {"high": 30, "medium": 90},
        # Average monthly transaction count: higher is better.
        "frequency": {"high": 4.0, "medium": 2.0},
        # Average monthly transaction amount: higher is better.
        "monetary": {"high": 3000.0, "medium": 1500.0},
    }

    STORE_REQUIRED = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
    ]
    SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
    WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]

    SEASONAL_PERIOD = 12
    TREND_UP_RATIO = 1.05
    TREND_FLAT_RATIO = 0.95

    def __init__(self, thresholds: dict | None = None) -> None:
        self.thresholds = self._merge_thresholds(thresholds)
        self._store_df: pd.DataFrame | None = None
        self._sales_df: pd.DataFrame | None = None
        self._warehouse_df: pd.DataFrame | None = None

    # ------------------------------------------------------------------ #
    # Configuration and loading
    # ------------------------------------------------------------------ #
    def _merge_thresholds(self, custom: dict | None) -> dict:
        merged = deepcopy(self.DEFAULT_THRESHOLDS)
        if custom:
            for dimension, values in custom.items():
                if dimension not in merged:
                    raise ValueError(f"Unknown RFM threshold dimension: {dimension}")
                merged[dimension].update(values)
        return merged

    def load_data(self, store_df, sales_df, warehouse_df) -> None:
        """Store the three simulated tables for later processing."""
        checks = [
            ("store_df", store_df, self.STORE_REQUIRED),
            ("sales_df", sales_df, self.SALES_REQUIRED),
            ("warehouse_df", warehouse_df, self.WAREHOUSE_REQUIRED),
        ]
        for name, df, required in checks:
            if not isinstance(df, pd.DataFrame):
                raise TypeError(f"{name} must be a pandas DataFrame")
            missing = [c for c in required if c not in df.columns]
            if missing:
                raise ValueError(f"{name} is missing columns: {missing}")

        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _ensure_loaded(self) -> None:
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Cleansing
    # ------------------------------------------------------------------ #
    @staticmethod
    def _clean_store_table(store_df: pd.DataFrame) -> pd.DataFrame:
        df = store_df.copy()
        brand = df["brand_name"]
        valid_brand = brand.notna() & (brand.astype(str).str.strip() != "")
        df["brand_name"] = brand.where(valid_brand, DEFAULT_BRAND_NAME).astype(object)
        # Key values are kept exactly as stored in the store dimension table.
        df["a_value_type"] = df["a_value_type"].astype(str).str.strip()
        df["opening_date"] = pd.to_datetime(df["opening_date"], errors="coerce")
        df = df.dropna(subset=["opening_date"])
        df = df.drop_duplicates(subset=["store_key"], keep="first")
        return df.reset_index(drop=True)

    @staticmethod
    def _clean_sales_table(sales_df: pd.DataFrame) -> pd.DataFrame:
        df = sales_df.copy()
        df["trans_date"] = pd.to_datetime(df["trans_date"], errors="coerce")
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        # Missing value handling: remove NULL amounts (and undated rows).
        df = df.dropna(subset=["trans_date", "amount"])
        # Outlier filtering: non-positive amounts.
        df = df[df["amount"] > 0]
        return df.reset_index(drop=True)

    @staticmethod
    def _clean_warehouse_table(warehouse_df: pd.DataFrame) -> pd.DataFrame:
        df = warehouse_df.copy()
        df["biz_id"] = df["biz_id"].astype(str)
        df = df.drop_duplicates(subset=["biz_id"], keep="first")
        return df.reset_index(drop=True)

    def data_integration(self) -> pd.DataFrame:
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._ensure_loaded()

        stores = self._clean_store_table(self._store_df)
        stores = stores[stores["a_value_type"] == HIGH_VALUE_TYPE]

        sales = self._clean_sales_table(self._sales_df)
        warehouse = self._clean_warehouse_table(self._warehouse_df)

        # Link store dimension and sales detail via store_key. A normalised
        # join key is used so that the original store_key values are preserved.
        stores = stores.assign(_join_key=stores["store_key"].astype(str))
        sales = sales.assign(_join_key=sales["store_key"].astype(str)).drop(columns=["store_key"])
        joined = sales.merge(stores, on="_join_key", how="inner").drop(columns=["_join_key"])

        # Outlier filtering: transactions before the store opening date.
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Link sales detail with warehouse information via biz_id.
        joined = joined.assign(biz_id=joined["biz_id"].astype(str))
        joined = joined.merge(warehouse, on="biz_id", how="left")

        # Deduplication on composite key, keeping the latest record
        # (first row after sorting trans_date descending).
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        joined = joined.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        joined = joined.reset_index(drop=True)
        return joined[INTEGRATED_COLUMNS].copy()

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """Per-store recency, average monthly frequency and average monthly monetary value."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        now = pd.Timestamp(datetime.now()).normalize()
        grouped = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - grouped["last_date"].dt.normalize()).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency.astype(int).to_numpy(),
                "frequency": (grouped["txn_count"] / months).astype(float).to_numpy(),
                "monetary": (grouped["total_amount"] / months).round(2).astype(float).to_numpy(),
            }
        )
        return result[RFM_COLUMNS].reset_index(drop=True)

    @staticmethod
    def _stl_decompose(values: np.ndarray, period: int = 12) -> tuple[float, float, float]:
        """STL-style decomposition returning the latest trend, seasonal and residual values.

        The LOESS smoother of classical STL is approximated with centered moving
        averages, and the seasonal component is the mean detrended value per
        position in the cycle. Two inner iterations are performed.
        """
        y = np.asarray(values, dtype=float)
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0

        seasonal_on = n >= 2 * period
        if seasonal_on:
            window = period + 1 if period % 2 == 0 else period
        else:
            window = max(1, min(n, max(3, n // 4)))

        positions = np.arange(n) % period if seasonal_on else None
        seasonal = np.zeros(n)
        trend = np.zeros(n)
        y_series = pd.Series(y)

        for _ in range(2):
            adjusted = y_series - seasonal
            trend = adjusted.rolling(window, center=True, min_periods=1).mean().to_numpy()
            if seasonal_on:
                detrended = y - trend
                cycle = np.array(
                    [detrended[positions == k].mean() for k in range(period)], dtype=float
                )
                cycle = cycle - cycle.mean()
                seasonal = cycle[positions]
            else:
                seasonal = np.zeros(n)

        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """STL-style decomposition of each store's monthly transaction amounts."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        rows = []
        for store_id, group in d.groupby("store_id"):
            series = group.set_index("trans_date")["amount"].sort_index()
            monthly_sum = series.resample("MS").sum()
            monthly_count = series.resample("MS").count()
            monthly = monthly_sum.where(monthly_count > 0)
            monthly = monthly.interpolate(method="linear", limit_direction="both")
            values = monthly.to_numpy(dtype=float)
            if np.isnan(values).all():
                values = np.zeros(1)
            trend, seasonal, residual = self._stl_decompose(values, self.SEASONAL_PERIOD)
            rows.append((store_id, trend, seasonal, residual))

        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """Value tag per store from RFM monetary level and STL trend component."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty and "trend" in decomp_df.columns:
            trend_part = decomp_df[["store_id", "trend"]].copy()
        else:
            trend_part = pd.DataFrame({"store_id": base["store_id"], "trend": np.nan})
        merged = base.merge(trend_part, on="store_id", how="left")

        monetary = merged["monetary"].astype(float).to_numpy()
        trend = merged["trend"].astype(float).to_numpy()
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(monetary > 0, trend / monetary, np.nan)

        conditions = [
            np.isnan(ratio),
            ratio >= self.TREND_UP_RATIO,
            ratio >= self.TREND_FLAT_RATIO,
        ]
        choices = ["Stable High Value", "Growth High Value", "Stable High Value"]
        tags = np.select(conditions, choices, default="Potential High Value")

        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})[
            TAG_COLUMNS
        ]

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    @staticmethod
    def _score_higher_better(values: np.ndarray, high: float, medium: float) -> np.ndarray:
        return np.where(values >= high, 3, np.where(values >= medium, 2, 1)).astype(int)

    @staticmethod
    def _score_lower_better(values: np.ndarray, high: float, medium: float) -> np.ndarray:
        return np.where(values <= high, 3, np.where(values <= medium, 2, 1)).astype(int)

    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Add R_score, F_score, M_score (1-3) and the 8-type segment label."""
        out = rfm_df.copy() if rfm_df is not None else pd.DataFrame(columns=RFM_COLUMNS)
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        t = self.thresholds
        recency = out["recency"].astype(float).to_numpy()
        frequency = out["frequency"].astype(float).to_numpy()
        monetary = out["monetary"].astype(float).to_numpy()

        r = self._score_lower_better(recency, t["recency_days"]["high"], t["recency_days"]["medium"])
        f = self._score_higher_better(frequency, t["frequency"]["high"], t["frequency"]["medium"])
        m = self._score_higher_better(monetary, t["monetary"]["high"], t["monetary"]["medium"])

        segments = [
            SEGMENT_MAP[(int(a == 3), int(b == 3), int(c == 3))] for a, b, c in zip(r, f, m)
        ]

        out["R_score"] = r
        out["F_score"] = f
        out["M_score"] = m
        out["segment"] = segments
        return out.reset_index(drop=True)

    def segment_statistics(self, df: pd.DataFrame) -> pd.DataFrame:
        """Store-count and amount-contribution proportions per segment type."""
        if df is None or df.empty:
            return pd.DataFrame(columns=SEGMENT_STAT_COLUMNS)

        total_stores = df["store_id"].nunique()
        total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())

        grouped = (
            df.groupby("segment")
            .agg(
                store_count=("store_id", "nunique"),
                amount=("amount", "sum"),
            )
            .reset_index()
        )
        grouped["store_count_proportion"] = grouped["store_count"] / total_stores
        if total_amount > 0:
            grouped["amount_contribution_proportion"] = grouped["amount"] / total_amount
        else:
            grouped["amount_contribution_proportion"] = 0.0
        grouped = grouped.sort_values("store_count", ascending=False).reset_index(drop=True)
        return grouped[SEGMENT_STAT_COLUMNS]

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    @staticmethod
    def _build_detail_link(store_key, store_id, biz_id, trans_date: str) -> str:
        """Build a properly encoded detail-page URL carrying all identifiers."""
        query = urlencode(
            {
                "store_key": str(store_key),
                "store_id": str(store_id),
                "biz_id": str(biz_id),
                "trans_date": str(trans_date),
            }
        )
        return f"{DETAIL_LINK_BASE}?{query}"

    def process_all(self) -> pd.DataFrame:
        """Run the full pipeline; returns one row per cleansed high-value transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        rfm_seg = self.rfm_segmentation(rfm)

        metrics = rfm_seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = integrated.merge(metrics, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            self._build_detail_link(sk, sid, bid, d)
            for sk, sid, bid, d in zip(
                result["store_key"],
                result["store_id"],
                result["biz_id"],
                date_str,
            )
        ]

        return result[PROCESSED_COLUMNS].reset_index(drop=True)
