"""Data integration, cleansing, feature engineering and RFM / STL analytics."""
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
# Relevant private domain types. None means every non-null private domain type is relevant.
RELEVANT_PRIVATE_DOMAIN_TYPES = None
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
STL_PERIOD = 12
MONTH_DAYS = 30
TREND_THRESHOLD = 0.02
# Base URL of the simulated data detail pages (warehouse / store / date are appended).
DETAIL_LINK_BASE = "https://repo.local"

# Configurable RFM industry thresholds.
# Recency: days since last transaction, lower is better.
# Frequency / Monetary: monthly averages, higher is better.
RFM_THRESHOLDS = {
    "recency": {"high": 30, "medium": 90},
    "frequency": {"high": 8, "medium": 3},
    "monetary": {"high": 5000, "medium": 1500},
}

# Keys are (R is high, F is high, M is high) where "high" means score 3.
SEGMENT_NAMES = {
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
PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
_JOIN_KEY = "_join_key"


class DataProcessor:
    """Loads simulated tables, cleanses and integrates them, and computes analytics."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

        if "opening_date" in self.store_df.columns:
            self.store_df["opening_date"] = pd.to_datetime(self.store_df["opening_date"], errors="coerce")
        if "trans_date" in self.sales_df.columns:
            self.sales_df["trans_date"] = pd.to_datetime(self.sales_df["trans_date"], errors="coerce")
        if "amount" in self.sales_df.columns:
            self.sales_df["amount"] = pd.to_numeric(self.sales_df["amount"], errors="coerce")

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data has not been loaded; call load_data first.")

    def data_integration(self):
        """Join, filter and cleanse the loaded tables.

        Returns the high-value store transactions with relevant private domain types joined
        with the warehouse table, after missing-value handling, outlier removal and deduplication.
        """
        self._require_loaded()
        store = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouse = self.warehouse_df.copy()

        # Missing value handling for brand names.
        if "brand_name" not in store.columns:
            store["brand_name"] = None
        brand = store["brand_name"].astype("object")
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.where(~blank, DEFAULT_BRAND_NAME)

        # Conditional filtering: high-value stores with relevant private domain types.
        if "a_value_type" in store.columns:
            store = store[store["a_value_type"] == HIGH_VALUE_TYPE]
        if RELEVANT_PRIVATE_DOMAIN_TYPES is None:
            store = store[store["private_domain_type"].notna()]
        else:
            store = store[store["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES)]
        store = store.drop_duplicates(subset=["store_key"])

        # Join store dimension with sales detail via store_key (normalised join key).
        store = store.assign(**{_JOIN_KEY: store["store_key"].astype(str)})
        sales = sales.assign(**{_JOIN_KEY: sales["store_key"].astype(str)})
        store_cols = [
            c for c in store.columns
            if c != "store_key" and c != _JOIN_KEY and c not in sales.columns
        ]
        store_sel = store[store_cols + [_JOIN_KEY]]
        merged = sales.merge(store_sel, on=_JOIN_KEY, how="inner").drop(columns=[_JOIN_KEY])

        # Join with warehouse information via biz_id.
        warehouse = warehouse.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Missing value handling for sales.
        merged = merged.dropna(subset=["trans_date", "amount"])

        # Outlier filtering.
        merged = merged[merged["amount"] > 0]
        if "opening_date" in merged.columns:
            merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Deduplication on composite key, keeping the latest trans_date.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return merged

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days to now), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"])

        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        )
        span_months = (grouped["last_date"] - grouped["first_date"]).dt.days / MONTH_DAYS
        months = span_months.clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(float)

        result = pd.DataFrame(
            {
                "store_id": grouped.index,
                "recency": recency.to_numpy(),
                "frequency": (grouped["txn_count"] / months).to_numpy(),
                "monetary": (grouped["total_amount"] / months).to_numpy(),
            }
        )
        return result.reset_index(drop=True)

    @staticmethod
    def _stl_lite(y):
        """Simplified STL-style decomposition returning (trend, seasonal, residual) arrays.

        Trend: centered moving average. Seasonal: mean detrended value per phase of
        STL_PERIOD (only when at least two full cycles exist). Residual: remainder.
        """
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n < 2:
            return y.copy(), np.zeros(n), np.zeros(n)

        period = STL_PERIOD if n >= 2 * STL_PERIOD else 0
        window = period if period else min(3, n)
        trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()

        if period:
            detrended = y - trend
            phase_means = np.array(
                [detrended[p::period].mean() for p in range(period)], dtype=float
            )
            phase_means = phase_means - phase_means.mean()
            seasonal = phase_means[np.arange(n) % period]
        else:
            seasonal = np.zeros(n)

        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """Per-store STL-style decomposition of the average monthly transaction amount.

        Output per store:
          trend    - relative monthly slope of the trend component (slope / mean level)
          seasonal - seasonal amplitude (max - min of the seasonal component)
          residual - standard deviation of the residual component
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"])

        rows = []
        for store_id, sub in data.groupby("store_id"):
            monthly = sub.groupby(sub["trans_date"].dt.to_period("M"))["amount"].mean()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index).astype(float)
            series = series.interpolate(limit_direction="both").fillna(0.0)
            y = series.to_numpy()
            n = len(y)

            trend, seasonal, residual = self._stl_lite(y)
            if n >= 2:
                slope = float(np.polyfit(np.arange(n), trend, 1)[0])
            else:
                slope = 0.0
            level = float(np.mean(trend)) if n else 0.0
            rel_trend = slope / abs(level) if abs(level) > 1e-9 else 0.0

            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(rel_trend),
                    "seasonal": float(np.ptp(seasonal)) if n else 0.0,
                    "residual": float(np.std(residual)) if n else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM metrics and STL trend into a value_tag per store."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        if decomp_df is None or decomp_df.empty:
            decomp = pd.DataFrame({"store_id": [], "trend": []})
        else:
            decomp = decomp_df[["store_id", "trend"]]

        merged = rfm_df[["store_id", "frequency"]].merge(decomp, on="store_id", how="left")
        trend = merged["trend"].fillna(0.0).to_numpy(dtype=float)
        frequency = merged["frequency"].to_numpy(dtype=float)
        freq_medium = RFM_THRESHOLDS["frequency"]["medium"]

        tags = np.select(
            [
                trend > TREND_THRESHOLD,
                trend < -TREND_THRESHOLD,
                frequency < freq_medium,
            ],
            ["Growth High Value", "Declining High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    def rfm_segmentation(self, rfm_df):
        """Score R, F, M into tiers 1-3 (3 = best) and assign one of 8 segments."""
        result = rfm_df.copy()
        if result.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                result[col] = pd.Series(dtype=object)
            return result

        t = RFM_THRESHOLDS
        r = result["recency"].astype(float).to_numpy()
        f = result["frequency"].astype(float).to_numpy()
        m = result["monetary"].astype(float).to_numpy()

        r_score = np.select([r <= t["recency"]["high"], r <= t["recency"]["medium"]], [3, 2], default=1)
        f_score = np.select([f >= t["frequency"]["high"], f >= t["frequency"]["medium"]], [3, 2], default=1)
        m_score = np.select([m >= t["monetary"]["high"], m >= t["monetary"]["medium"]], [3, 2], default=1)

        result["R_score"] = r_score.astype(int)
        result["F_score"] = f_score.astype(int)
        result["M_score"] = m_score.astype(int)
        result["segment"] = [
            SEGMENT_NAMES[(bool(rs == 3), bool(fs == 3), bool(ms == 3))]
            for rs, fs, ms in zip(r_score, f_score, m_score)
        ]
        return result

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=list(df.columns) + PROCESSED_EXTRA_COLUMNS)

        analysis = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(analysis)
        decomp = self.time_series_decomposition(analysis)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        per_store = segmented[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )

        result = df.merge(per_store, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        # Detail page URL: warehouse (git_repo) / store (store_id) / transaction date (YYYY-MM-DD).
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + "/"
            + result["git_repo"].astype(str)
            + "/"
            + result["store_id"].astype(str)
            + "/"
            + dates
        )
        return result.reset_index(drop=True)
