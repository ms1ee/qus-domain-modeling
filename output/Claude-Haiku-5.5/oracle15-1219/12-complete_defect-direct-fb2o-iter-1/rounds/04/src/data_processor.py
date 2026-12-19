"""Data integration, cleansing, RFM metrics, STL-style decomposition and segmentation."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Dict, Optional

import numpy as np
import pandas as pd


DETAIL_LINK_BASE = "https://simulated-data.local/store-details"

# Segment lookup: code = R_high*4 + F_high*2 + M_high*1 (high means score 3)
SEGMENT_BY_CODE: Dict[int, str] = {
    7: "High-Value Customer",            # R=1 F=1 M=1
    3: "Important Retention Customer",   # R=0 F=1 M=1
    5: "Important Development Customer", # R=1 F=0 M=1
    1: "Important Recovery Customer",    # R=0 F=0 M=1
    6: "General Value Customer",         # R=1 F=1 M=0
    2: "General Retained Customer",      # R=0 F=1 M=0
    4: "General New Customer",           # R=1 F=0 M=0
    0: "General Development Customer",   # R=0 F=0 M=0
}
SEGMENT_NAMES = list(SEGMENT_BY_CODE.values())

# Required columns: the minimum needed to join and filter.
STORE_REQUIRED = ["store_key", "a_value_type"]
SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_REQUIRED = ["biz_id"]

HIGH_VALUE_LABEL = "high value"


def _normalize_value_type(value) -> str:
    """Normalize a value-type label for comparison (case, spaces, _ and -)."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ""
    text = str(value).strip().lower().replace("_", " ").replace("-", " ")
    return re.sub(r"\s+", " ", text)


def _require_columns(df: pd.DataFrame, columns, name: str) -> None:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"{name} table is missing columns: {missing}")


class DataProcessor:
    """Runs the full cleansing, feature engineering and segmentation pipeline."""

    DEFAULT_THRESHOLDS = {
        "recency_high_days": 30,       # recency <= 30 -> R score 3
        "recency_mid_days": 90,        # recency <= 90 -> R score 2
        "frequency_high": 5.0,         # monthly transactions >= 5 -> F score 3
        "frequency_mid": 2.0,          # monthly transactions >= 2 -> F score 2
        "monetary_high": None,         # None -> quantile based
        "monetary_mid": None,          # None -> quantile based
        "monetary_high_quantile": 0.67,
        "monetary_mid_quantile": 0.33,
        "trend_threshold": 0.02,       # relative monthly trend growth threshold
        "stable_recency_days": 90,
    }
    SEASONAL_PERIOD = 12

    def __init__(self, thresholds: Optional[dict] = None):
        self.thresholds = dict(self.DEFAULT_THRESHOLDS)
        if thresholds:
            self.thresholds.update(thresholds)
        self._store_df: Optional[pd.DataFrame] = None
        self._sales_df: Optional[pd.DataFrame] = None
        self._warehouse_df: Optional[pd.DataFrame] = None
        self._processed_df: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy() if store_df is not None else None
        self._sales_df = sales_df.copy() if sales_df is not None else None
        self._warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def _ensure_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self) -> pd.DataFrame:
        """Clean, join, deduplicate and filter the tables into one transaction table."""
        self._ensure_loaded()
        _require_columns(self._store_df, STORE_REQUIRED, "store")
        _require_columns(self._sales_df, SALES_REQUIRED, "sales")
        _require_columns(self._warehouse_df, WAREHOUSE_REQUIRED, "warehouse")

        # ---- store dimension: optional fields, defaults, high-value filter ----
        store = self._store_df.copy()
        if "store_id" not in store.columns:
            store["store_id"] = store["store_key"].map(lambda k: f"S{str(k)}")
        if "brand_name" not in store.columns:
            store["brand_name"] = None
        if "org_path" not in store.columns:
            store["org_path"] = "Unknown"
        if "private_domain_type" not in store.columns:
            store["private_domain_type"] = "Unknown"
        brand = store["brand_name"]
        missing_brand = brand.isna() | brand.astype(str).str.strip().eq("")
        store.loc[missing_brand, "brand_name"] = "Unknown Brand"

        has_opening = "opening_date" in store.columns
        if has_opening:
            store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        is_high = store["a_value_type"].map(_normalize_value_type) == HIGH_VALUE_LABEL
        store = store[is_high]
        store = store.drop_duplicates(subset=["store_key"], keep="first").copy()

        # ---- sales detail cleansing ----
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]
        # store_id always comes from the store dimension via store_key.
        sales = sales.drop(columns=["store_id"], errors="ignore")

        # ---- join sales with store dimension via store_key ----
        merged = sales.merge(store, on="store_key", how="inner")

        # ---- outlier filter: transactions before store opening date ----
        if has_opening:
            merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # ---- deduplicate on composite key, keeping the latest record ----
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )

        # ---- join with warehouse information via biz_id ----
        wh_cols = ["biz_id"] + [c for c in ["git_repo"] if c in self._warehouse_df.columns]
        wh = self._warehouse_df[wh_cols].drop_duplicates(subset=["biz_id"], keep="first").copy()
        if "git_repo" not in wh.columns:
            wh["git_repo"] = "Unknown Warehouse"
        merged = merged.merge(wh, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna("Unknown Warehouse")

        merged = merged.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return merged.copy()

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """Per store: recency (days to now), frequency and monetary (monthly averages)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        agg = data.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        recency = (now - agg["last_date"]).dt.days
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        frequency = agg["txn_count"].astype(float) / months
        monetary = agg["total_amount"].astype(float) / months

        return pd.DataFrame({
            "store_id": agg["store_id"].values,
            "recency": recency.astype(int).values,
            "frequency": frequency.values,
            "monetary": monetary.values,
        }, columns=columns)

    # ------------------------------------------------------------------
    # Time series decomposition (STL-style, numpy/pandas only)
    # ------------------------------------------------------------------
    @staticmethod
    def _stl_decompose(values: np.ndarray, months: np.ndarray, period: int = 12,
                       iterations: int = 2):
        """Simplified STL: iterative moving-average trend + month-of-year seasonal."""
        n = len(values)
        values = np.asarray(values, dtype=float)
        if n == 0:
            return np.zeros(0), np.zeros(0), np.zeros(0)

        if n < 2 * period:
            x = np.arange(n, dtype=float)
            if n >= 2:
                slope, intercept = np.polyfit(x, values, 1)
                trend = slope * x + intercept
            else:
                trend = values.copy()
            seasonal = np.zeros(n)
            residual = values - trend - seasonal
            return trend, seasonal, residual

        seasonal = np.zeros(n)
        trend = values.copy()
        for _ in range(iterations):
            deseasonal = values - seasonal
            trend_series = pd.Series(deseasonal).rolling(
                period, center=True, min_periods=1
            ).mean()
            trend_series = trend_series.rolling(3, center=True, min_periods=1).mean()
            trend = trend_series.to_numpy()
            detrended = values - trend
            pattern = pd.Series(detrended).groupby(months).mean()
            pattern = pattern - pattern.mean()
            seasonal = pd.Series(months).map(pattern).fillna(0.0).to_numpy()

        residual = values - trend - seasonal
        return trend, seasonal, residual

    @staticmethod
    def _trend_rate(values: np.ndarray, trend: np.ndarray) -> float:
        """Relative monthly growth rate of the trend component."""
        n = len(trend)
        if n < 2:
            return 0.0
        x = np.arange(n, dtype=float)
        slope = np.polyfit(x, trend, 1)[0]
        level = float(np.mean(np.abs(values)))
        if level == 0:
            level = 1.0
        return float(slope / level)

    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """Per store STL-style decomposition of monthly transaction amounts.

        Output columns (numbers, relative to the store's mean monthly level):
          trend    - relative monthly growth rate of the trend component
          seasonal - relative amplitude (max - min) of the seasonal component
          residual - relative standard deviation of the residual component
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        rows = []
        for store_id, group in data.groupby("store_id"):
            series = group.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").sum()
            values = monthly.to_numpy(dtype=float)
            months = np.asarray(monthly.index.month)
            trend, seasonal, residual = self._stl_decompose(
                values, months, period=self.SEASONAL_PERIOD
            )
            level = float(np.mean(np.abs(values))) if len(values) else 0.0
            if level == 0:
                level = 1.0
            seasonal_amp = float(seasonal.max() - seasonal.min()) if len(seasonal) else 0.0
            residual_std = float(np.std(residual)) if len(residual) else 0.0
            rows.append({
                "store_id": store_id,
                "trend": self._trend_rate(values, trend),
                "seasonal": seasonal_amp / level,
                "residual": residual_std / level,
            })
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """One row per store with value_tag combining RFM recency and STL trend."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "recency"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]].copy()
        else:
            trend_df = pd.DataFrame(columns=["store_id", "trend"])
        merged = base.merge(trend_df, on="store_id", how="left")
        merged["trend"] = pd.to_numeric(merged["trend"], errors="coerce").fillna(0.0)

        thr = float(self.thresholds["trend_threshold"])
        growth = merged["trend"] > thr
        stable = (merged["trend"].abs() <= thr) & (
            merged["recency"] <= self.thresholds["stable_recency_days"]
        )
        merged["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[columns].reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Score R/F/M in tiers 1-3 (3 = best) and assign one of 8 segments."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        rec = out["recency"].astype(float).to_numpy()
        freq = out["frequency"].astype(float).to_numpy()
        mon = out["monetary"].astype(float)

        t = self.thresholds
        r_score = np.where(
            rec <= t["recency_high_days"], 3,
            np.where(rec <= t["recency_mid_days"], 2, 1),
        ).astype(int)
        f_score = np.where(
            freq >= t["frequency_high"], 3,
            np.where(freq >= t["frequency_mid"], 2, 1),
        ).astype(int)

        m_high = t["monetary_high"]
        m_mid = t["monetary_mid"]
        if m_high is None:
            m_high = float(mon.quantile(t["monetary_high_quantile"]))
        if m_mid is None:
            m_mid = float(mon.quantile(t["monetary_mid_quantile"]))
        mv = mon.to_numpy()
        m_score = np.where(mv >= m_high, 3, np.where(mv >= m_mid, 2, 1)).astype(int)

        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score

        codes = (r_score == 3).astype(int) * 4 + (f_score == 3).astype(int) * 2 \
            + (m_score == 3).astype(int)
        out["segment"] = [SEGMENT_BY_CODE[int(c)] for c in codes]
        return out

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self) -> pd.DataFrame:
        """Run the full pipeline; one row per transaction of high-value stores."""
        integrated = self.data_integration()
        extra_cols = ["recency", "frequency", "monetary", "R_score", "F_score",
                      "M_score", "segment", "value_tag"]

        if integrated.empty:
            result = integrated.copy()
            for col in extra_cols:
                result[col] = pd.Series(dtype=object)
            result["detail_link"] = pd.Series(dtype=object)
            self._processed_df = result
            return result.copy()

        rfm_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = seg[["store_id", "recency", "frequency", "monetary",
                        "R_score", "F_score", "M_score", "segment"]]
        result = integrated.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + "?store_key=" + result["store_key"].astype(str)
            + "&store_id=" + result["store_id"].astype(str)
            + "&biz_id=" + result["biz_id"].astype(str)
            + "&trans_date=" + date_str
        )

        result = result.reset_index(drop=True)
        self._processed_df = result
        return result.copy()
