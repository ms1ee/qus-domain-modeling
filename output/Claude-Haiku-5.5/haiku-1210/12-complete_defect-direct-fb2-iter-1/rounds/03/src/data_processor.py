"""Data integration, cleansing, feature engineering, RFM segmentation and output assembly."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
TREND_THRESHOLD = 0.02  # relative monthly trend threshold for value tags
DETAIL_LINK_BASE = "https://simulated-bi.local/store-detail"

# Configurable RFM thresholds.
#   Recency (days since last transaction): <= R_high -> 3, <= R_mid -> 2, else 1
#   Frequency (avg transactions per month): >= F_high -> 3, >= F_mid -> 2, else 1
#   Monetary (avg amount per month): >= M_high -> 3, >= M_mid -> 2, else 1
DEFAULT_RFM_THRESHOLDS = {
    "R_high": 30,
    "R_mid": 90,
    "F_high": 1.0,
    "F_mid": 0.3,
    "M_high": 1000.0,
    "M_mid": 300.0,
    "dormant_days": 180,
}

SEGMENT_NAMES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

# Keys: (R is high, F is high, M is high)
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
PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "trans_date",
    "biz_id",
    "amount",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _decompose_series(values):
    """Additive decomposition of a monthly series into trend, seasonal and residual.

    Trend is a centered moving average; seasonal is the mean detrended value per
    position in the cycle (centered to zero mean); residual is the remainder.
    Pure numpy/pandas implementation (STL-style, no external statistics package).
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return np.array([]), np.array([]), np.array([])
    period = 12 if n >= 24 else (2 if n >= 4 else 1)
    if period > 1:
        trend = pd.Series(y).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
        detrended = y - trend
        idx = np.arange(n) % period
        pattern = np.array([detrended[idx == k].mean() for k in range(period)])
        pattern = pattern - pattern.mean()
        seasonal = pattern[idx]
    else:
        trend = y.copy()
        seasonal = np.zeros(n)
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _norm_key(series):
    """Normalize a join key so that int/float/str variants with the same value compare equal."""
    def _one(v):
        if pd.isna(v):
            return ""
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v).strip()
    return series.map(_one)


class DataProcessor:
    """Runs the full analytics pipeline on the loaded store, sales and warehouse tables."""

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = dict(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        store = store_df.copy()
        store["brand_name"] = (
            store["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND)
        )
        store["a_value_type"] = store["a_value_type"].astype(str).str.strip()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        sales = sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        warehouse = warehouse_df.copy()

        self._store_df = store
        self._sales_df = sales
        self._warehouse_df = warehouse

    def _require_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # -------------------------------------------------------------- integration
    def data_integration(self):
        """Join store, sales and warehouse tables and keep only high-value stores.

        Store dimension and sales detail are linked via store_key; sales detail and
        warehouse information are linked via biz_id. Join keys are compared in
        normalized form, while the original column values are kept in the output.
        """
        self._require_loaded()
        store = self._store_df.copy()
        sales = self._sales_df.copy()
        warehouse = self._warehouse_df.copy()

        # Store dimension <-> sales detail via store_key
        store["_store_join"] = _norm_key(store["store_key"])
        sales["_store_join"] = _norm_key(sales["store_key"])
        store_side = store.drop(columns=["store_key"]).drop_duplicates(subset=["_store_join"])
        joined = sales.merge(store_side, on="_store_join", how="inner")

        # Sales detail <-> warehouse information via biz_id
        warehouse["_biz_join"] = _norm_key(warehouse["biz_id"])
        warehouse_side = warehouse.drop(columns=["biz_id"]).drop_duplicates(subset=["_biz_join"])
        joined["_biz_join"] = _norm_key(joined["biz_id"])
        joined = joined.merge(warehouse_side, on="_biz_join", how="left")

        # Conditional filtering: high-value stores only
        joined = joined[joined["a_value_type"].astype(str).str.strip() == HIGH_VALUE_TYPE]
        joined = joined.drop(columns=["_store_join", "_biz_join"], errors="ignore")
        return joined.reset_index(drop=True)

    # ----------------------------------------------------------------- cleansing
    def _cleanse(self, df):
        data = df.copy()
        data["brand_name"] = data["brand_name"].fillna(DEFAULT_BRAND)
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date"])
        data = data[data["amount"] > 0]
        # Remove transactions earlier than the store opening date (keep if opening unknown)
        data = data[~(data["trans_date"] < data["opening_date"])]
        # Deduplicate on composite key, keeping the latest record (sorted by trans_date desc)
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        data = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return data.reset_index(drop=True)

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency (per month), monetary (per month)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        now = pd.Timestamp(datetime.now())
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        grouped = data.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        grouped["recency"] = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(int)
        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        grouped["frequency"] = grouped["tx_count"] / months
        grouped["monetary"] = grouped["total_amount"] / months
        return grouped[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------- time series decomposition
    def time_series_decomposition(self, df):
        """One row per store with trend, seasonal and residual features of monthly amounts.

        trend: relative linear slope of the trend component (per month, scaled by mean level)
        seasonal: last seasonal component value (scaled by mean level)
        residual: mean residual component (scaled by mean level)
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = (
                grp.set_index("trans_date")["amount"].resample("MS").sum().astype(float)
            )
            y = monthly.to_numpy()
            trend, seasonal, residual = _decompose_series(y)
            n = len(trend)
            slope = float(np.polyfit(np.arange(n), trend, 1)[0]) if n >= 2 else 0.0
            level = max(abs(float(np.mean(y))), 1e-9)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": round(slope / level, 6),
                    "seasonal": round(float(seasonal[-1]) / level, 6),
                    "residual": round(float(np.mean(residual)) / level, 6),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # --------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag combining RFM recency and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])
        base = rfm_df[["store_id", "recency"]].copy()
        trend = decomp_df[["store_id", "trend"]] if decomp_df is not None and not decomp_df.empty \
            else pd.DataFrame({"store_id": [], "trend": []})
        merged = base.merge(trend, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(0.0)

        growth = merged["trend"] >= TREND_THRESHOLD
        potential = (merged["trend"] <= -TREND_THRESHOLD) | (
            merged["recency"] > self.rfm_thresholds["dormant_days"]
        )
        tags = np.select(
            [growth, potential],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------- RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3, 3 = best) and segment columns."""
        out = rfm_df.copy()
        t = self.rfm_thresholds
        out["R_score"] = np.select(
            [out["recency"] <= t["R_high"], out["recency"] <= t["R_mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        out["F_score"] = np.select(
            [out["frequency"] >= t["F_high"], out["frequency"] >= t["F_mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        out["M_score"] = np.select(
            [out["monetary"] >= t["M_high"], out["monetary"] >= t["M_mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        out["segment"] = [
            SEGMENT_MAP[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out.reset_index(drop=True)

    # ------------------------------------------------------------- full pipeline
    def process_all(self):
        """Run the whole pipeline; one row per cleansed high-value transaction."""
        joined = self.data_integration()
        if joined.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)
        cleaned = self._cleanse(joined)
        if cleaned.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metric_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        rfm_seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        seg_cols = rfm_seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = cleaned.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + "?store_id=" + result["store_id"].map(lambda v: str(v).strip())
            + "&store_key=" + result["store_key"].map(lambda v: _norm_key(pd.Series([v])).iloc[0])
            + "&biz_id=" + result["biz_id"].map(lambda v: str(v).strip())
            + "&trans_date=" + date_str
        )
        result = result.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return result[PROCESSED_COLUMNS]
