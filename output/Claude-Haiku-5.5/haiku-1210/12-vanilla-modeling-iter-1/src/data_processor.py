"""Data integration, cleansing, feature engineering, RFM segmentation and STL-style decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPE = "High Value"
ALLOWED_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
UNKNOWN_BRAND = "Unknown Brand"
STL_PERIOD = 12

# Configurable industry thresholds used for R/F/M scoring (3 = best tier).
RFM_THRESHOLDS = {
    "recency_high_max": 30,     # days since last transaction; <= this -> R score 3
    "recency_mid_max": 90,      # <= this -> R score 2, otherwise 1
    "frequency_high_min": 4,    # average monthly transactions; >= this -> F score 3
    "frequency_mid_min": 2,     # >= this -> F score 2, otherwise 1
    "monetary_high_min": 5000,  # average monthly amount; >= this -> M score 3
    "monetary_mid_min": 1000,   # >= this -> M score 2, otherwise 1
}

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

JOINED_COLUMN_ORDER = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
]


def _stl_decompose(values, positions, period=STL_PERIOD, iterations=2):
    """Simplified STL-style decomposition using moving-average trend and seasonal averaging.

    Returns (trend, seasonal, residual) numpy arrays with the same length as values.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n < 2 * period:
        trend = pd.Series(y).rolling(window=min(3, n), center=True, min_periods=1).mean().to_numpy()
        seasonal = np.zeros(n)
        residual = y - trend
        return trend, seasonal, residual

    trend = pd.Series(y).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
    seasonal = np.zeros(n)
    for _ in range(iterations):
        detrended = y - trend
        pattern = pd.Series(detrended).groupby(np.asarray(positions)).mean()
        pattern = pattern - pattern.mean()
        seasonal = pattern.reindex(np.asarray(positions)).to_numpy()
        deseasonalized = y - seasonal
        trend = pd.Series(deseasonalized).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full analytics pipeline over loaded store, sales and warehouse tables."""

    def __init__(self, rfm_thresholds=None):
        self._thresholds = dict(RFM_THRESHOLDS)
        if rfm_thresholds:
            self._thresholds.update(rfm_thresholds)
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _ensure_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join, filter and cleanse the loaded tables. Returns one row per transaction."""
        self._ensure_loaded()

        store = self._store_df.copy()
        sales = self._sales_df.copy()
        warehouse = self._warehouse_df.copy()

        # Missing value handling for store dimension.
        store["brand_name"] = store["brand_name"].fillna("").astype(str).str.strip()
        store.loc[store["brand_name"] == "", "brand_name"] = UNKNOWN_BRAND

        # Conditional filtering on high-value stores and private domain types.
        mask = (store["a_value_type"] == HIGH_VALUE_TYPE) & store["private_domain_type"].isin(ALLOWED_DOMAIN_TYPES)
        store = store.loc[mask].copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"])
        store = store.drop(columns=["store_id"], errors="ignore")
        store = store.drop_duplicates(subset=["store_key"])

        # Sales cleansing: types and NULL amounts.
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        warehouse = warehouse.drop_duplicates(subset=["biz_id"])[["biz_id", "git_repo"]]

        # Multi-table joins.
        merged = sales.merge(store, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering.
        merged = merged[(merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])]

        # Deduplication on composite key, keeping the latest transaction record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        cols = [c for c in JOINED_COLUMN_ORDER if c in merged.columns]
        merged = merged[cols].sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return merged.reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (avg monthly tx), monetary (avg monthly amount)."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        now = pd.Timestamp(datetime.now())
        grouped = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        )
        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0)
        recency = (now - grouped["last_date"]).dt.days.astype(int)

        out = pd.DataFrame({
            "store_id": grouped.index,
            "recency": recency.to_numpy(),
            "frequency": (grouped["tx_count"] / months).to_numpy(dtype=float),
            "monetary": (grouped["total_amount"] / months).to_numpy(dtype=float),
        })
        return out.reset_index(drop=True)

    def time_series_decomposition(self, df):
        """One row per store: trend, seasonal, residual (latest values) of the monthly average amount series."""
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d["month"] = d["trans_date"].dt.to_period("M").dt.to_timestamp()

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.groupby("month")["amount"].mean().sort_index()
            idx = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            series = monthly.reindex(idx).interpolate(limit_direction="both")
            values = series.to_numpy(dtype=float)
            positions = np.asarray(idx.month) - 1
            trend, seasonal, residual = _stl_decompose(values, positions, STL_PERIOD)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=cols)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from RFM metrics and STL trend."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "frequency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
            merged = base.merge(trend_df, on="store_id", how="left")
        else:
            merged = base.copy()
            merged["trend"] = np.nan

        trend = merged["trend"].fillna(merged["monetary"])
        monetary = merged["monetary"]
        median_freq = merged["frequency"].median()

        growth = (monetary > 0) & (trend > monetary * 1.05)
        potential = merged["frequency"] < median_freq
        merged["value_tag"] = np.select(
            [growth, potential],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return merged[cols].reset_index(drop=True)

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy().reset_index(drop=True)
        t = self._thresholds

        rec = pd.to_numeric(out["recency"], errors="coerce").astype(float)
        freq = pd.to_numeric(out["frequency"], errors="coerce").astype(float)
        mon = pd.to_numeric(out["monetary"], errors="coerce").astype(float)

        out["R_score"] = np.select(
            [rec <= t["recency_high_max"], rec <= t["recency_mid_max"]], [3, 2], default=1
        ).astype(int)
        out["F_score"] = np.select(
            [freq >= t["frequency_high_min"], freq >= t["frequency_mid_min"]], [3, 2], default=1
        ).astype(int)
        out["M_score"] = np.select(
            [mon >= t["monetary_high_min"], mon >= t["monetary_mid_min"]], [3, 2], default=1
        ).astype(int)

        out["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    def process_all(self):
        """Runs the whole pipeline; returns one row per transaction with analytics columns."""
        self._ensure_loaded()
        result_cols = [
            "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
            "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
        ]
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=result_cols)

        metric_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(rfm[["store_id", "recency", "frequency", "monetary"]], on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags[["store_id", "value_tag"]], on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result[result_cols].reset_index(drop=True)

    def segment_statistics(self, processed_df):
        """Store count and transaction amount contribution proportions per segment."""
        cols = ["segment", "store_count", "store_count_proportion", "amount_contribution_proportion"]
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(columns=cols)

        stores = processed_df[["store_id", "segment"]].drop_duplicates(subset=["store_id"])
        counts = stores.groupby("segment")["store_id"].size()
        total_stores = counts.sum()

        amounts = processed_df.groupby("segment")["amount"].sum()
        total_amount = amounts.sum()

        out = pd.DataFrame({
            "store_count": counts,
            "store_count_proportion": counts / total_stores,
            "amount_contribution_proportion": amounts.reindex(counts.index) / total_amount
            if total_amount else 0.0,
        })
        out = out.reset_index().sort_values("store_count", ascending=False, kind="mergesort")
        return out[cols].reset_index(drop=True)
