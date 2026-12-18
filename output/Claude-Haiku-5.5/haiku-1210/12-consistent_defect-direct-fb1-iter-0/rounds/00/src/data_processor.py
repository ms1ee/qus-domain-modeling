"""Data integration, cleansing, RFM metrics, STL-style decomposition and segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
TARGET_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
UNKNOWN_BRAND = "Unknown Brand"

# Configurable industry-style thresholds.
# recency_weeks: score 3 if weeks <= high, 2 if weeks <= medium, else 1 (lower is better).
# frequency / monetary: score 3 if value >= high, 2 if value >= medium, else 1.
RFM_THRESHOLDS = {
    "recency_weeks": {"high": 4.0, "medium": 12.0},
    "frequency": {"high": 0.5, "medium": 0.2},
    "monetary": {"high": 1000.0, "medium": 500.0},
}

# Key: (R is high, F is high, M is high) -> segment name
SEGMENT_MAP = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}

RECENT_DAYS = 90
GROWTH_RATIO = 1.1


def _stl_like_decompose(values, period=12):
    """Additive STL-style decomposition (moving-average trend + periodic seasonal).

    Implemented with numpy/pandas only, since statsmodels is not an allowed dependency.
    Returns (trend, seasonal, residual) arrays with the same length as values.
    """
    values = np.asarray(values, dtype=float)
    n = len(values)
    if n < 4:
        trend = values.copy()
        seasonal = np.zeros(n)
        residual = values - trend - seasonal
        return trend, seasonal, residual

    period = max(2, min(period, n // 2))
    trend = pd.Series(values).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
    detrended = values - trend
    positions = np.arange(n) % period
    season_means = np.array([detrended[positions == p].mean() for p in range(period)])
    season_means = season_means - season_means.mean()
    seasonal = season_means[positions]
    residual = values - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full cleansing, analytics and segmentation pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.processed_df = None
        self.rfm_thresholds = {k: dict(v) for k, v in RFM_THRESHOLDS.items()}
        self.recent_days = RECENT_DAYS

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None
        self.integrated_df = None
        self.processed_df = None

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data has not been loaded; call load_data first.")

    # ------------------------------------------------- integration and cleansing
    def data_integration(self):
        self._require_loaded()

        # Store dimension: fill missing brand names and filter high-value stores.
        stores = self.store_df.copy()
        brand = stores["brand_name"]
        is_blank = brand.isna() | (brand.astype(str).str.strip() == "")
        stores["brand_name"] = brand.where(~is_blank, UNKNOWN_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])
        stores = stores[
            stores["a_value_type"].isin(HIGH_VALUE_TYPES)
            & stores["private_domain_type"].isin(TARGET_PRIVATE_DOMAIN_TYPES)
        ]

        # Sales detail: type conversion and missing / outlier removal.
        sales = self.sales_df.copy()
        sales = sales.drop(columns=["store_id"], errors="ignore")  # store_id comes from store dimension
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna()]
        sales = sales[sales["amount"] > 0]

        # Join store dimension and sales via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged[merged["trans_date"].notna() & (merged["trans_date"] >= merged["opening_date"])]

        # Join with warehouse information via biz_id.
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates("biz_id")
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        merged = merged.reset_index(drop=True)

        self.integrated_df = merged
        return merged.copy()

    # ------------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        stats = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (stats["last_date"] - stats["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        recency = (now - stats["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame({
            "store_id": stats["store_id"],
            "recency": recency.astype(int),
            "frequency": (stats["txn_count"] / months).round(4),
            "monetary": (stats["total_amount"] / months).round(2),
        })
        return result.reset_index(drop=True)

    # ------------------------------------------------------ time series decomposition
    def time_series_decomposition(self, df):
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        records = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
            )
            if monthly.empty:
                continue
            values = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_like_decompose(values)
            records.append({
                "store_id": store_id,
                "trend": round(float(trend[-1]), 4),
                "seasonal": round(float(seasonal[-1]), 4),
                "residual": round(float(residual[-1]), 4),
            })
        return pd.DataFrame(records, columns=columns)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        columns = ["store_id", "value_tag"]
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "recency", "monetary"]].copy()
        if decomp_df is not None and len(decomp_df) > 0:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan
        trend = base["trend"].fillna(0.0)

        recent = base["recency"] <= self.recent_days
        growing = trend > base["monetary"] * GROWTH_RATIO
        base["value_tag"] = np.select(
            [recent & growing, recent],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return base[columns].reset_index(drop=True)

    # --------------------------------------------------------- RFM segmentation
    def rfm_segmentation(self, rfm_df):
        result = rfm_df.copy()
        if len(result) == 0:
            for col in ["R_score", "F_score", "M_score"]:
                result[col] = pd.Series(dtype=int)
            result["segment"] = pd.Series(dtype=object)
            return result

        th = self.rfm_thresholds
        weeks = result["recency"].astype(float) / 7.0
        freq = result["frequency"].astype(float)
        money = result["monetary"].astype(float)

        result["R_score"] = np.where(
            weeks <= th["recency_weeks"]["high"], 3,
            np.where(weeks <= th["recency_weeks"]["medium"], 2, 1),
        ).astype(int)
        result["F_score"] = np.where(
            freq >= th["frequency"]["high"], 3,
            np.where(freq >= th["frequency"]["medium"], 2, 1),
        ).astype(int)
        result["M_score"] = np.where(
            money >= th["monetary"]["high"], 3,
            np.where(money >= th["monetary"]["medium"], 2, 1),
        ).astype(int)

        keys = zip(
            (result["R_score"] == 3).astype(int),
            (result["F_score"] == 3).astype(int),
            (result["M_score"] == 3).astype(int),
        )
        result["segment"] = [SEGMENT_MAP[k] for k in keys]
        return result.reset_index(drop=True)

    # ----------------------------------------------------------- full pipeline
    def process_all(self):
        integrated = self.data_integration()
        extra_cols = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
        columns = list(integrated.columns) + extra_cols
        if integrated.empty:
            self.processed_df = pd.DataFrame(columns=columns)
            return self.processed_df.copy()

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[["store_id", "segment"]]

        store_info = rfm.merge(seg, on="store_id", how="left").merge(tags, on="store_id", how="left")
        result = integrated.merge(store_info, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + date_str
        )
        result = result.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        result = result.reset_index(drop=True)
        self.processed_df = result
        return result.copy()

    # ------------------------------------------------------- segment statistics
    @staticmethod
    def segment_statistics(df):
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        total_stores = df["store_id"].nunique()
        total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())
        stats = df.assign(amount=pd.to_numeric(df["amount"], errors="coerce")).groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        stats["store_ratio"] = (stats["store_count"] / total_stores).round(4) if total_stores else 0.0
        if total_amount:
            stats["amount_ratio"] = (stats["amount_total"] / total_amount).round(4)
        else:
            stats["amount_ratio"] = 0.0
        return stats[columns].sort_values("store_count", ascending=False).reset_index(drop=True)
