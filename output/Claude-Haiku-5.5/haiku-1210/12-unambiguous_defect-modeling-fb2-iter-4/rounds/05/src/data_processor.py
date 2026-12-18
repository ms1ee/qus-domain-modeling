"""Data integration, cleansing, feature engineering, RFM segmentation and the full pipeline."""

import re
from datetime import datetime

import numpy as np
import pandas as pd

from config import (
    DEFAULT_BRAND_NAME,
    HIGH_VALUE_TYPE,
    RELEVANT_PRIVATE_DOMAIN_TYPES,
    RFM_THRESHOLDS,
    SEGMENT_MAP,
    SEGMENT_NAMES,
    STL_PERIOD,
    VALUE_TAG_GROWTH,
    VALUE_TAG_POTENTIAL,
    VALUE_TAG_STABLE,
    VALUE_TAG_THRESHOLDS,
)
from models import make_detail_uri

UNKNOWN_WAREHOUSE = "UNKNOWN_WAREHOUSE"
RELEVANT_TYPE_KEYWORDS = ["mini program", "official account", "enterprise wechat", "wechat", "private domain"]

JOINED_COLUMNS = ["store_key", "store_id", "brand_name", "org_path", "private_domain_type",
                  "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_COLUMNS = ["store_id", "recency", "frequency", "monetary",
                   "R_score", "F_score", "M_score", "segment"]
FINAL_COLUMNS = JOINED_COLUMNS + ["recency", "frequency", "monetary",
                                  "segment", "value_tag", "detail_link"]
STAT_COLUMNS = ["segment_type", "store_count", "store_count_proportion",
                "amount", "amount_contribution_proportion"]


def _stl_components(values, period=STL_PERIOD):
    """
    Simplified STL-style decomposition implemented with numpy only.

    Trend: centered moving average over one seasonal period (2 x MA for even periods).
    Seasonal: mean of detrended values per cycle position, centered to zero mean.
    Residual: observation - trend - seasonal.
    Short series (fewer than two seasonal cycles) use a linear trend and no seasonality.
    Returns the (trend, seasonal, residual) values at the latest period.
    """
    y = np.asarray(values, dtype=float)
    n = y.size
    if n == 0:
        return 0.0, 0.0, 0.0
    if n == 1:
        return float(y[0]), 0.0, 0.0

    if period >= 2 and n >= 2 * period:
        if period % 2 == 0:
            kernel = np.concatenate(([0.5], np.ones(period - 1), [0.5])) / period
        else:
            kernel = np.ones(period) / period
        half = kernel.size // 2
        valid = np.convolve(y, kernel, mode="valid")
        trend = np.concatenate((
            np.full(half, valid[0]),
            valid,
            np.full(n - valid.size - half, valid[-1]),
        ))
        detrended = y - trend
        pattern = np.array([detrended[i::period].mean() for i in range(period)])
        pattern = pattern - pattern.mean()
        seasonal = pattern[np.arange(n) % period]
    else:
        x = np.arange(n, dtype=float)
        slope, intercept = np.polyfit(x, y, 1)
        trend = slope * x + intercept
        seasonal = np.zeros(n)

    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


def compute_segment_statistics(df):
    """Store-count and amount-contribution proportions per RFM segment type."""
    if df is None or df.empty or "segment" not in df.columns:
        return pd.DataFrame(columns=STAT_COLUMNS)

    total_stores = df["store_id"].nunique()
    total_amount = float(df["amount"].sum())
    grouped = df.groupby("segment").agg(store_count=("store_id", "nunique"),
                                        amount=("amount", "sum"))
    grouped = grouped.reindex(SEGMENT_NAMES, fill_value=0)

    store_counts = grouped["store_count"].astype(int).to_numpy()
    amounts = grouped["amount"].astype(float).to_numpy()
    store_prop = store_counts / total_stores if total_stores > 0 else np.zeros(len(store_counts))
    amount_prop = amounts / total_amount if total_amount > 0 else np.zeros(len(amounts))

    return pd.DataFrame({
        "segment_type": list(grouped.index),
        "store_count": store_counts,
        "store_count_proportion": store_prop,
        "amount": amounts,
        "amount_contribution_proportion": amount_prop,
    }, columns=STAT_COLUMNS)


def _normalize_key(series):
    """Normalize join keys to stripped strings so that equal keys always match."""
    return series.astype(str).str.strip()


def _compact(value):
    """Lowercase and strip everything except letters and digits for tolerant label matching."""
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def _is_high_value(value):
    return _compact(value) == _compact(HIGH_VALUE_TYPE)


def _is_relevant_private_domain(value):
    v = str(value).strip().lower()
    compact_relevant = {_compact(t) for t in RELEVANT_PRIVATE_DOMAIN_TYPES}
    if _compact(v) in compact_relevant:
        return True
    return any(keyword in v for keyword in RELEVANT_TYPE_KEYWORDS)


class DataProcessor:
    """Runs cleansing, feature engineering, RFM segmentation and the whole pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.rfm_thresholds = dict(RFM_THRESHOLDS)
        self.value_tag_thresholds = dict(VALUE_TAG_THRESHOLDS)
        self.stl_period = STL_PERIOD

    # ------------------------------------------------------------------ loading
    @staticmethod
    def _copy_or_empty(df):
        return pd.DataFrame() if df is None else df.copy()

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = self._copy_or_empty(store_df)
        self.sales_df = self._copy_or_empty(sales_df)
        self.warehouse_df = self._copy_or_empty(warehouse_df)

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data must be loaded with load_data() before processing.")

    # --------------------------------------------------------------- cleansing
    def _clean_stores(self):
        stores = self.store_df.copy()
        stores["store_key"] = _normalize_key(stores["store_key"])
        stores["store_id"] = _normalize_key(stores["store_id"])
        brand = stores["brand_name"].fillna("").astype(str).str.strip()
        brand = brand.where(brand != "", DEFAULT_BRAND_NAME)
        stores["brand_name"] = brand
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")
        return stores

    def _filter_high_value_stores(self, stores):
        is_high = stores["a_value_type"].map(_is_high_value).astype(bool)
        is_relevant = stores["private_domain_type"].map(_is_relevant_private_domain).astype(bool)
        return stores[is_high & is_relevant]

    def _clean_sales(self):
        sales = self.sales_df.copy()
        sales["store_key"] = _normalize_key(sales["store_key"])
        sales["biz_id"] = _normalize_key(sales["biz_id"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        # Missing value handling: remove records with NULL amount
        return sales.dropna(subset=["trans_date", "amount"])

    def _prepare_sales(self, df):
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        return d.dropna(subset=["store_id", "trans_date", "amount"])

    # ------------------------------------------------------------- integration
    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._require_loaded()

        stores = self._filter_high_value_stores(self._clean_stores())
        sales = self._clean_sales()

        # Multi-table join: store dimension <-> sales via store_key
        merged = sales.merge(stores, on="store_key", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening date
        merged = merged[merged["amount"] > 0]
        merged = merged[~(merged["trans_date"] < merged["opening_date"])]

        # Deduplication on biz_id + trans_date + store_id, keeping the latest record
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Join sales with warehouse information via biz_id (left join keeps every sales row)
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].copy()
        warehouse["biz_id"] = _normalize_key(warehouse["biz_id"])
        warehouse["git_repo"] = warehouse["git_repo"].astype(str).str.strip()
        warehouse = warehouse.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna("")
        merged["git_repo"] = merged["git_repo"].where(merged["git_repo"] != "", UNKNOWN_WAREHOUSE)

        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return merged.loc[:, JOINED_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (avg monthly txns), monetary (avg monthly amount)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        d = self._prepare_sales(df)
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (agg["last_date"] - agg["first_date"]).dt.days.astype(float)
        months = np.maximum(span_days / 30.0, 1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)

        return pd.DataFrame({
            "store_id": agg["store_id"].values,
            "recency": recency.values,
            "frequency": (agg["txn_count"].astype(float) / months).values,
            "monetary": (agg["total_amount"].astype(float) / months).values,
        }, columns=RFM_COLUMNS)

    # ------------------------------------------------- time-series decomposition
    def time_series_decomposition(self, df):
        """One row per store with the latest trend, seasonal and residual of monthly amounts."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        d = self._prepare_sales(df)

        rows = []
        for store_id, g in d.groupby("store_id"):
            periods = g["trans_date"].dt.to_period("M")
            monthly = g["amount"].groupby(periods).sum()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index).astype(float).interpolate(limit_direction="both")
            trend, seasonal, residual = _stl_components(series.to_numpy(), self.stl_period)
            rows.append({"store_id": store_id, "trend": trend,
                         "seasonal": seasonal, "residual": residual})
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag from the STL trend relative to average monthly amount."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy().reset_index(drop=True)
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan

        monetary = base["monetary"].astype(float)
        trend = base["trend"].astype(float).fillna(monetary)
        safe_monetary = monetary.where(monetary > 0, np.nan)
        ratio = (trend / safe_monetary).fillna(1.0).to_numpy()

        growth = self.value_tag_thresholds["growth_ratio"]
        stable = self.value_tag_thresholds["stable_ratio"]
        tags = np.select(
            [ratio >= growth, ratio >= stable],
            [VALUE_TAG_GROWTH, VALUE_TAG_STABLE],
            default=VALUE_TAG_POTENTIAL,
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags},
                            columns=TAG_COLUMNS)

    # ------------------------------------------------------- RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3, 3 = best tier) and the 8-type segment."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=SEGMENT_COLUMNS)

        d = rfm_df.copy().reset_index(drop=True)
        t = self.rfm_thresholds
        rec = d["recency"].astype(float).to_numpy()
        freq = d["frequency"].astype(float).to_numpy()
        mon = d["monetary"].astype(float).to_numpy()

        # Recency: fewer days since last purchase is better
        d["R_score"] = np.select([rec <= t["recency_high"], rec <= t["recency_mid"]],
                                 [3, 2], default=1)
        d["F_score"] = np.select([freq >= t["frequency_high"], freq >= t["frequency_mid"]],
                                 [3, 2], default=1)
        d["M_score"] = np.select([mon >= t["monetary_high"], mon >= t["monetary_mid"]],
                                 [3, 2], default=1)

        segments = []
        for r, f, m in zip(d["R_score"].to_numpy(), d["F_score"].to_numpy(), d["M_score"].to_numpy()):
            key = (int(r == 3), int(f == 3), int(m == 3))
            segments.append(SEGMENT_MAP[key])
        d["segment"] = segments
        return d[SEGMENT_COLUMNS]

    def segment_statistics(self, df):
        """Store-count and amount-contribution proportions per segment type."""
        return compute_segment_statistics(df)

    # ---------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        joined = self.data_integration()
        if joined.empty:
            return pd.DataFrame(columns=FINAL_COLUMNS)

        base = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = joined.merge(rfm, on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        result["detail_link"] = [
            make_detail_uri(repo, key, store, dt.strftime("%Y-%m-%d"))
            for repo, key, store, dt in zip(result["git_repo"], result["store_key"],
                                            result["store_id"], result["trans_date"])
        ]
        return result[FINAL_COLUMNS].reset_index(drop=True)
