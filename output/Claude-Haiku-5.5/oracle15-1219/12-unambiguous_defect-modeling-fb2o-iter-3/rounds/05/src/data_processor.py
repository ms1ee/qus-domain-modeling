"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

from config import (
    DEFAULT_BRAND_NAME,
    FREQUENCY_THRESHOLDS,
    GROWTH_TREND_RATIO,
    HIGH_VALUE_LABEL,
    MONETARY_THRESHOLDS,
    RECENCY_THRESHOLDS,
    SEGMENT_MAP,
    STABLE_TREND_RATIO,
    STALE_RECENCY_DAYS,
    STL_PERIOD,
)

# Base of the repository URI used for drill-down detail links.
DETAIL_LINK_BASE = "https://repo.local"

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


def _normalize_label(series):
    """Trim and lowercase text labels so that matching is robust to case and spacing."""
    return series.astype(str).str.strip().str.lower()


def _stl_decompose(y, period=STL_PERIOD, n_iter=2):
    """Simplified STL-style additive decomposition using numpy and pandas only.

    Trend is obtained by centered moving-average smoothing (a loess-like smoother),
    seasonal by averaging detrended values per position in the cycle, and the
    residual is the remainder. Series shorter than two full periods get no
    seasonal component.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return np.zeros(0), np.zeros(0), np.zeros(0)
    if n < 3:
        return y.copy(), np.zeros(n), np.zeros(n)

    seasonal_enabled = n >= 2 * period
    if seasonal_enabled:
        window = period + 1 if period % 2 == 0 else period
    else:
        window = 3

    seasonal = np.zeros(n)
    trend = y.copy()
    pos = np.arange(n) % period
    for _ in range(n_iter):
        deseasoned = y - seasonal
        trend = (
            pd.Series(deseasoned)
            .rolling(window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        if seasonal_enabled:
            detrended = y - trend
            cycle = np.array([detrended[pos == p].mean() for p in range(period)])
            cycle = cycle - cycle.mean()
            seasonal = cycle[pos]
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _score_lower_better(values, thresholds):
    return np.select(
        [values <= thresholds["high"], values <= thresholds["mid"]],
        [3, 2],
        default=1,
    ).astype(int)


def _score_higher_better(values, thresholds):
    return np.select(
        [values >= thresholds["high"], values >= thresholds["mid"]],
        [3, 2],
        default=1,
    ).astype(int)


class DataProcessor:
    """Runs the full analytics pipeline over the loaded simulated tables."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = None if store_df is None else store_df.copy()
        self._sales_df = None if sales_df is None else sales_df.copy()
        self._warehouse_df = None if warehouse_df is None else warehouse_df.copy()

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("Data not loaded. Call load_data() first.")

    def data_integration(self):
        """Join store, sales and warehouse tables and keep only high-value stores.

        Stores are retained when a_value_type is 'High Value'. No additional
        private_domain_type restriction is applied, since the PRD does not
        enumerate the relevant types; every private domain type is considered
        relevant.
        """
        self._check_loaded()
        stores = self._store_df
        a_value = _normalize_label(stores["a_value_type"])
        high_stores = stores.loc[a_value == HIGH_VALUE_LABEL.strip().lower()]
        joined = self._sales_df.merge(high_stores, on="store_key", how="inner")
        joined = joined.merge(self._warehouse_df, on="biz_id", how="inner")
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Cleansing and deduplication
    # ------------------------------------------------------------------ #
    def cleanse_data(self, df):
        """Fill missing brands, drop NULL/non-positive amounts, pre-opening transactions, duplicates."""
        d = df.copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["opening_date"] = pd.to_datetime(d["opening_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        brand = d["brand_name"]
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        d["brand_name"] = brand.mask(blank, DEFAULT_BRAND_NAME)

        d = d[d["amount"].notna()]
        d = d[(d["amount"] > 0) & (d["trans_date"] >= d["opening_date"])]

        # Keep the latest record per composite key (first row after descending sort)
        d = d.sort_values("trans_date", ascending=False, kind="mergesort")
        d = d.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return d.sort_index().reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["amount"])
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        g = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            total_amount=("amount", "sum"),
            tx_count=("amount", "size"),
        )
        months = ((g["last_date"] - g["first_date"]).dt.days / 30).clip(lower=1.0)
        recency = (now - g["last_date"]).dt.days.clip(lower=0)

        out = pd.DataFrame(
            {
                "store_id": g.index.to_numpy(),
                "recency": recency.astype(int).to_numpy(),
                "frequency": (g["tx_count"] / months).to_numpy(dtype=float),
                "monetary": (g["total_amount"] / months).to_numpy(dtype=float),
            }
        )
        return out.reset_index(drop=True)

    def time_series_decomposition(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["amount"])
        if d.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        d["month"] = d["trans_date"].dt.to_period("M")

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.groupby("month")["amount"].sum().sort_index()
            full_range = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_range, fill_value=0.0).astype(float)
            y = series.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(y, STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or decomp_df is None or rfm_df.empty or decomp_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)
        m = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if m.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        safe_monetary = m["monetary"].where(m["monetary"] > 0, np.nan)
        ratio = (m["trend"] / safe_monetary).fillna(0.0).to_numpy(dtype=float)

        tags = []
        for rec, rat in zip(m["recency"].to_numpy(), ratio):
            if rec > STALE_RECENCY_DAYS or rat < STABLE_TREND_RATIO:
                tags.append("Potential High Value")
            elif rat >= GROWTH_TREND_RATIO:
                tags.append("Growth High Value")
            else:
                tags.append("Stable High Value")
        return pd.DataFrame({"store_id": m["store_id"].to_numpy(), "value_tag": tags})

    def rfm_segmentation(self, rfm_df):
        cols = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)
        d = rfm_df[RFM_COLUMNS].copy().reset_index(drop=True)
        r = d["recency"].to_numpy(dtype=float)
        f = d["frequency"].to_numpy(dtype=float)
        m = d["monetary"].to_numpy(dtype=float)

        d["R_score"] = _score_lower_better(r, RECENCY_THRESHOLDS)
        d["F_score"] = _score_higher_better(f, FREQUENCY_THRESHOLDS)
        d["M_score"] = _score_higher_better(m, MONETARY_THRESHOLDS)
        d["segment"] = [
            SEGMENT_MAP[(bool(rs == 3), bool(fs == 3), bool(ms == 3))]
            for rs, fs, ms in zip(d["R_score"], d["F_score"], d["M_score"])
        ]
        return d[cols]

    # ------------------------------------------------------------------ #
    # Segment statistics and filtering
    # ------------------------------------------------------------------ #
    @staticmethod
    def segment_statistics(processed_df):
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(columns=SEGMENT_STAT_COLUMNS)
        total_stores = processed_df["store_id"].nunique()
        total_amount = float(processed_df["amount"].sum())

        store_level = processed_df.drop_duplicates(subset=["store_id"])
        counts = store_level.groupby("segment")["store_id"].nunique()
        amounts = processed_df.groupby("segment")["amount"].sum()

        stats = pd.DataFrame(
            {
                "segment": counts.index.to_numpy(),
                "store_count": counts.to_numpy(dtype=int),
                "amount": amounts.reindex(counts.index).to_numpy(dtype=float),
            }
        )
        stats["store_count_proportion"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_contribution_proportion"] = (
            stats["amount"] / total_amount if total_amount else 0.0
        )
        return stats[SEGMENT_STAT_COLUMNS].reset_index(drop=True)

    @staticmethod
    def filter_by_segment(processed_df, segment):
        if processed_df is None or processed_df.empty:
            return pd.DataFrame() if processed_df is None else processed_df.copy()
        return processed_df[processed_df["segment"] == segment].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    @staticmethod
    def _build_detail_link(df):
        """Build repository URIs referring to the warehouse (biz_id), store (store_key) and date.

        Format: https://repo.local/<git_repo>/<biz_id>/stores/<store_key>/<YYYY-MM-DD>
        """
        date_str = pd.to_datetime(df["trans_date"]).dt.strftime("%Y-%m-%d")
        return (
            DETAIL_LINK_BASE
            + "/"
            + df["git_repo"].astype(str)
            + "/"
            + df["biz_id"].astype(str)
            + "/stores/"
            + df["store_key"].astype(str)
            + "/"
            + date_str
        )

    def process_all(self):
        integrated = self.data_integration()
        if integrated.empty:
            return integrated
        cleaned = self.cleanse_data(integrated)
        if cleaned.empty:
            return cleaned

        rfm_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_info = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = cleaned.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = self._build_detail_link(result)
        return result.reset_index(drop=True)
