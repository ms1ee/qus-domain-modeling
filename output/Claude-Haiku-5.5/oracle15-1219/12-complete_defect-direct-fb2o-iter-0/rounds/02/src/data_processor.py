"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime
from urllib.parse import quote

import numpy as np
import pandas as pd


DETAIL_LINK_BASE = "https://simulated.local/store-detail"
HIGH_VALUE_LABEL = "High Value"

# Configurable industry thresholds: (high_threshold, mid_threshold)
RFM_THRESHOLDS = {
    "recency_days": (30, 90),       # days since last transaction: <=30 -> 3, <=90 -> 2, else 1
    "frequency": (2.0, 1.0),        # average monthly transactions: >=2 -> 3, >=1 -> 2, else 1
    "monetary": (1000.0, 300.0),    # average monthly transaction amount: >=1000 -> 3, >=300 -> 2, else 1
}

# Key: (R is high, F is high, M is high) -> segment name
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

PROCESSED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


def _stl_decompose(values, iterations=2):
    """Simplified STL-style decomposition (trend, seasonal, residual) using numpy/pandas.

    Trend is a centered moving average; seasonal is the mean detrended value per
    phase of the period (centered to zero mean); residual is the remainder.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return np.array([]), np.array([]), np.array([])

    period = 12 if n >= 24 else (2 if n >= 4 else 1)
    window = period if period > 1 else min(3, n)

    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(iterations):
        trend = (
            pd.Series(y - seasonal)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        if period > 1:
            detrended = y - trend
            phase = np.arange(n) % period
            phase_means = np.array([detrended[phase == p].mean() for p in range(period)])
            phase_means -= phase_means.mean()
            seasonal = phase_means[phase]
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _score(values, thresholds, lower_is_better):
    """Score values 1-3 where 3 is the best tier."""
    high, mid = thresholds
    v = np.asarray(values, dtype=float)
    if lower_is_better:
        return np.where(v <= high, 3, np.where(v <= mid, 2, 1)).astype(int)
    return np.where(v >= high, 3, np.where(v >= mid, 2, 1)).astype(int)


class DataProcessor:
    """Loads simulated tables, integrates, cleanses and computes store analytics."""

    def __init__(self, thresholds=None, trend_threshold=0.02):
        self.thresholds = {**RFM_THRESHOLDS, **(thresholds or {})}
        self.trend_threshold = trend_threshold
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("Data not loaded. Call load_data() first.")

    def data_integration(self):
        """Join store and sales tables on store_key, keep only High Value stores,
        then attach warehouse information via biz_id (left join keeps all sales rows)."""
        self._check_loaded()
        normalized_type = self._store_df["a_value_type"].astype(str).str.strip().str.lower()
        stores = self._store_df[normalized_type == HIGH_VALUE_LABEL.lower()]
        warehouses = self._warehouse_df.drop_duplicates(subset="biz_id")
        merged = stores.merge(self._sales_df, on="store_key", how="inner")
        merged = merged.merge(warehouses, on="biz_id", how="left")
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Cleansing
    # ------------------------------------------------------------------
    def _cleanse(self, df):
        if df.empty:
            return df.copy()
        out = df.copy()

        # Missing brand -> default value
        brand = out["brand_name"].astype("object")
        brand_missing = brand.isna() | brand.astype(str).str.strip().eq("")
        out["brand_name"] = brand.where(~brand_missing, "Unknown Brand")

        # Remove NULL amounts
        out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
        out = out[out["amount"].notna()]

        # Parse dates
        out["trans_date"] = pd.to_datetime(out["trans_date"], errors="coerce")
        out["opening_date"] = pd.to_datetime(out["opening_date"], errors="coerce")
        out = out[out["trans_date"].notna() & out["opening_date"].notna()]

        # Outlier filtering: non-positive amounts and transactions before opening
        out = out[(out["amount"] > 0) & (out["trans_date"] >= out["opening_date"])]

        # Deduplication on composite key, keeping the latest record by trans_date
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        out = out.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return out

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Compute per-store recency (days), frequency and monetary (monthly averages)."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        stats = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = datetime.now()
        stats["recency"] = (now - stats["last_date"]).dt.days.astype(float)
        months = ((stats["last_date"] - stats["first_date"]).dt.days / 30.0).clip(lower=1.0)
        stats["frequency"] = stats["txn_count"] / months
        stats["monetary"] = stats["total_amount"] / months
        return stats[cols].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.

        Returns one row per store with:
            trend    - slope of the trend component (change per month)
            seasonal - latest seasonal component value
            residual - latest residual component value
        """
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = (
                grp.sort_values("trans_date")
                .set_index("trans_date")["amount"]
                .resample("MS")
                .sum()
            )
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(y)
            n = len(trend)
            slope = float(np.polyfit(np.arange(n), trend, 1)[0]) if n >= 2 else 0.0
            rows.append({
                "store_id": store_id,
                "trend": slope,
                "seasonal": float(seasonal[-1]) if n else 0.0,
                "residual": float(residual[-1]) if n else 0.0,
            })
        return pd.DataFrame(rows, columns=cols)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Generate value_tag per store from RFM monetary level and STL trend.

        Relative monthly trend = trend slope / average monthly amount.
        - relative trend >  threshold  -> "Growth High Value"
        - relative trend < -threshold  -> "Potential High Value" (declining, recoverable)
        - otherwise                    -> "Stable High Value"
        """
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
        else:
            trend_df = pd.DataFrame({"store_id": [], "trend": []})
        merged = base.merge(trend_df, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(0.0)

        denom = merged["monetary"].abs().where(merged["monetary"].abs() > 1e-9, 1e-9)
        rel = merged["trend"] / denom
        tags = np.select(
            [rel > self.trend_threshold, rel < -self.trend_threshold],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"], "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Add R/F/M scores (1-3, 3 best) and the segment label."""
        df = rfm_df.copy()
        if df.empty:
            for c in ["R_score", "F_score", "M_score"]:
                df[c] = pd.Series(dtype=int)
            df["segment"] = pd.Series(dtype=object)
            return df

        df["R_score"] = _score(df["recency"], self.thresholds["recency_days"], lower_is_better=True)
        df["F_score"] = _score(df["frequency"], self.thresholds["frequency"], lower_is_better=False)
        df["M_score"] = _score(df["monetary"], self.thresholds["monetary"], lower_is_better=False)

        segments = []
        for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"]):
            key = (bool(r >= 3), bool(f >= 3), bool(m >= 3))
            segments.append(SEGMENT_MAP[key])
        df["segment"] = segments
        return df

    # ------------------------------------------------------------------
    # Detail link
    # ------------------------------------------------------------------
    @staticmethod
    def _build_detail_links(df):
        """Build copyable detail links with store_key, store_id, biz_id and trans_date (YYYY-MM-DD)."""
        date_str = pd.to_datetime(df["trans_date"]).dt.strftime("%Y-%m-%d")
        links = []
        for key, sid, biz, d in zip(df["store_key"], df["store_id"], df["biz_id"], date_str):
            links.append(
                f"{DETAIL_LINK_BASE}?store_key={quote(str(key), safe='')}"
                f"&store_id={quote(str(sid), safe='')}"
                f"&biz_id={quote(str(biz), safe='')}"
                f"&trans_date={quote(str(d), safe='')}"
            )
        return pd.Series(links, index=df.index, dtype=object)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        cleaned = self._cleanse(integrated)
        if cleaned.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        rfm = self.calculate_rfm_metrics(cleaned)
        decomp = self.time_series_decomposition(cleaned)
        segmented = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        store_level = segmented[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = cleaned.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = self._build_detail_links(result)
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
