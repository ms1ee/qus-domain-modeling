"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

RELEVANT_PRIVATE_DOMAIN_TYPES = ["Mini Program", "Enterprise WeChat", "App Member"]
HIGH_VALUE_LABEL = "High Value"
DEFAULT_BRAND = "Unknown Brand"

# Configurable industry thresholds.
# recency: days since last transaction (lower is better)
# frequency: average monthly transaction count (higher is better)
# monetary: average monthly transaction amount (higher is better)
RFM_THRESHOLDS = {
    "recency": {"high": 30, "mid": 90},
    "frequency": {"high": 4, "mid": 2},
    "monetary": {"high": 5000, "mid": 1000},
}
RECENT_DAYS_FOR_TAG = 90
SEASONAL_PERIOD = 12

SEGMENT_HIGH_VALUE = "High-Value Customer"
SEGMENT_IMPORTANT_RETENTION = "Important Retention Customer"
SEGMENT_IMPORTANT_DEVELOPMENT = "Important Development Customer"
SEGMENT_IMPORTANT_RECOVERY = "Important Recovery Customer"
SEGMENT_GENERAL_VALUE = "General Value Customer"
SEGMENT_GENERAL_RETAINED = "General Retained Customer"
SEGMENT_GENERAL_NEW = "General New Customer"
SEGMENT_GENERAL_DEVELOPMENT = "General Development Customer"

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


def _stl_like_decompose(y, period):
    """Simplified STL-style decomposition using centered moving averages.

    Returns (trend, seasonal, residual) numpy arrays of the same length as y.
    Falls back to a linear trend with zero seasonality for short series.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.array([], dtype=float)
        return empty, empty, empty
    if n < 2:
        trend = y.copy()
        seasonal = np.zeros(n)
        return trend, seasonal, y - trend - seasonal

    if period >= 2 and n >= 2 * period:
        s = pd.Series(y)
        ma = s.rolling(period, center=True, min_periods=1).mean()
        if period % 2 == 0:
            ma = ma.rolling(2, center=True, min_periods=1).mean()
        trend = ma.interpolate(limit_direction="both").to_numpy(dtype=float)
        detrended = y - trend
        pos = np.arange(n) % period
        pattern = np.array([detrended[pos == k].mean() for k in range(period)])
        pattern = pattern - pattern.mean()
        seasonal = pattern[pos]
    else:
        x = np.arange(n, dtype=float)
        coef = np.polyfit(x, y, 1)
        trend = np.polyval(coef, x)
        seasonal = np.zeros(n)

    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Loads simulated tables, joins and filters them, and computes analytics."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data not loaded; call load_data() first")

    def data_integration(self):
        """Join the loaded tables and keep only relevant high-value store rows."""
        self._require_loaded()

        stores = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouse = self.warehouse_df.copy()

        # Conditional filtering: high-value stores with relevant private domain types
        mask = stores["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES)
        if "a_value_type" in stores.columns:
            mask = mask & (stores["a_value_type"] == HIGH_VALUE_LABEL)
        stores = stores[mask].copy()
        if "opening_date" in stores.columns:
            stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        # Multi-table join: store dimension via store_key, warehouse via biz_id
        df = sales.merge(stores, on="store_key", how="inner")
        df = df.merge(warehouse, on="biz_id", how="inner")
        return df.reset_index(drop=True)

    def _cleanse(self, df):
        """Missing-value handling, outlier filtering and deduplication."""
        if df is None or df.empty:
            return df

        df = df.copy()
        # Missing value handling
        if "brand_name" in df.columns:
            df["brand_name"] = df["brand_name"].replace("", np.nan)
            df["brand_name"] = df["brand_name"].fillna(DEFAULT_BRAND)
        df = df.dropna(subset=["amount", "trans_date"])

        # Outlier filtering
        df = df[df["amount"] > 0]
        if "opening_date" in df.columns:
            df = df[df["trans_date"] >= df["opening_date"]]
        df = df.copy()

        # Deduplication on biz_id + trans_date + store_id, keeping latest record
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        df = df.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return df

    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency (days), frequency and monetary (monthly)."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"])

        now = pd.Timestamp(datetime.now())
        g = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        span_days = (g["last_date"] - g["first_date"]).dt.days.astype(float)
        months = (span_days / 30.0).clip(lower=1.0)
        g["recency"] = (now - g["last_date"]).dt.days.clip(lower=0)
        g["frequency"] = g["tx_count"].astype(float) / months
        g["monetary"] = g["total_amount"].astype(float) / months
        return g[cols].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """Decompose each store's monthly amount series.

        trend: slope of the trend component (change per month)
        seasonal: latest seasonal component value
        residual: latest residual component value
        """
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"])

        records = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.set_index("trans_date")["amount"].resample("MS").sum()
            full_idx = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            monthly = monthly.reindex(full_idx, fill_value=0.0)
            trend, seasonal, residual = _stl_like_decompose(
                monthly.to_numpy(dtype=float), SEASONAL_PERIOD
            )
            if len(trend) >= 2:
                slope = float(np.polyfit(np.arange(len(trend), dtype=float), trend, 1)[0])
            else:
                slope = 0.0
            records.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(records, columns=cols)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Generate value_tag per store from RFM recency and STL trend."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        if decomp_df is None or decomp_df.empty:
            decomp_df = pd.DataFrame(columns=["store_id", "trend"])

        m = rfm_df[["store_id", "recency"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        m["trend"] = m["trend"].fillna(0.0)
        growing = m["trend"] > 0
        active = m["recency"] <= RECENT_DAYS_FOR_TAG
        m["value_tag"] = np.select(
            [growing & active, active],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return m[cols].reset_index(drop=True)

    def rfm_segmentation(self, rfm_df):
        """Score R/F/M in tiers 1-3 (3 = best) and assign one of 8 segments."""
        out = rfm_df.copy() if rfm_df is not None else pd.DataFrame(
            columns=["store_id", "recency", "frequency", "monetary"]
        )
        if out.empty:
            for c in ["R_score", "F_score", "M_score", "segment"]:
                out[c] = pd.Series(dtype=object if c == "segment" else int)
            return out

        r = out["recency"].astype(float).to_numpy()
        f = out["frequency"].astype(float).to_numpy()
        m = out["monetary"].astype(float).to_numpy()
        th = RFM_THRESHOLDS

        r_score = np.where(
            r <= th["recency"]["high"], 3, np.where(r <= th["recency"]["mid"], 2, 1)
        )
        f_score = np.where(
            f >= th["frequency"]["high"], 3, np.where(f >= th["frequency"]["mid"], 2, 1)
        )
        m_score = np.where(
            m >= th["monetary"]["high"], 3, np.where(m >= th["monetary"]["mid"], 2, 1)
        )
        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score

        r_hi = r_score == 3
        f_hi = f_score == 3
        m_hi = m_score == 3
        conditions = [
            r_hi & f_hi & m_hi,
            ~r_hi & f_hi & m_hi,
            r_hi & ~f_hi & m_hi,
            ~r_hi & ~f_hi & m_hi,
            r_hi & f_hi & ~m_hi,
            ~r_hi & f_hi & ~m_hi,
            r_hi & ~f_hi & ~m_hi,
        ]
        choices = [
            SEGMENT_HIGH_VALUE,
            SEGMENT_IMPORTANT_RETENTION,
            SEGMENT_IMPORTANT_DEVELOPMENT,
            SEGMENT_IMPORTANT_RECOVERY,
            SEGMENT_GENERAL_VALUE,
            SEGMENT_GENERAL_RETAINED,
            SEGMENT_GENERAL_NEW,
        ]
        out["segment"] = np.select(conditions, choices, default=SEGMENT_GENERAL_DEVELOPMENT)
        return out.reset_index(drop=True)

    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        df = self._cleanse(self.data_integration())
        if df is None or df.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(rfm, on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + date_str
        )
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
