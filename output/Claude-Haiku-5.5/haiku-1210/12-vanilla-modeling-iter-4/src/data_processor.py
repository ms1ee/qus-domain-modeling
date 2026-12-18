"""Data extraction integration, cleansing, feature engineering, RFM segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
ALLOWED_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"

# Keys are (R_is_high, F_is_high, M_is_high); a dimension counts as high only at score 3.
SEGMENT_NAMES = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}

# Configurable industry thresholds.
# recency: days since last transaction (lower is better)
# frequency: average monthly transactions (higher is better)
# monetary: average monthly transaction amount (higher is better)
DEFAULT_THRESHOLDS = {
    "recency": {"high": 30.0, "mid": 90.0},
    "frequency": {"high": 1.0, "mid": 0.5},
    "monetary": {"high": 2000.0, "mid": 800.0},
}

# Relative trend band used for value tag classification.
TREND_BAND = 0.05

STORE_REQUIRED = ["store_key", "store_id", "brand_name", "org_path",
                  "private_domain_type", "a_value_type", "opening_date"]
SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_STAT_COLUMNS = [
    "segment",
    "store_count",
    "store_count_proportion",
    "total_amount",
    "amount_contribution_proportion",
]


def _stl_centered_ma(values, period):
    """Centered moving average with 2x MA for even periods; edges are interpolated."""
    s = pd.Series(values, dtype=float)
    if period % 2 == 0:
        ma = s.rolling(period, center=True).mean()
        ma = ma.rolling(2).mean().shift(-1)
    else:
        ma = s.rolling(period, center=True).mean()
    ma = ma.interpolate(limit_direction="both")
    ma = ma.fillna(float(s.mean()))
    return ma.to_numpy(dtype=float)


def _stl_decompose(y, period=12, iterations=2):
    """
    STL-style decomposition (trend / seasonal / residual) implemented with numpy/pandas.
    Uses an iterative centered-moving-average trend and phase-averaged seasonal component.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return np.zeros(0), np.zeros(0), np.zeros(0)

    if n < 2 * period:
        window = min(3, n)
        trend = pd.Series(y).rolling(window, center=True, min_periods=1).mean().to_numpy(dtype=float)
        seasonal = np.zeros(n)
        resid = y - trend - seasonal
        return trend, seasonal, resid

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    phase = np.arange(n) % period
    for _ in range(iterations):
        deseason = y - seasonal
        trend = _stl_centered_ma(deseason, period)
        detrended = y - trend
        profile = np.array([detrended[phase == p].mean() for p in range(period)])
        profile = profile - profile.mean()
        seasonal = profile[phase]
    resid = y - trend - seasonal
    return trend, seasonal, resid


class DataProcessor:
    """Runs integration, cleansing, RFM, STL decomposition, tagging and segmentation."""

    def __init__(self, thresholds=None):
        self.thresholds = {k: dict(v) for k, v in DEFAULT_THRESHOLDS.items()}
        if thresholds:
            for k, v in thresholds.items():
                if k in self.thresholds and isinstance(v, dict):
                    self.thresholds[k].update(v)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        for name, df, req in (
            ("store_df", store_df, STORE_REQUIRED),
            ("sales_df", sales_df, SALES_REQUIRED),
            ("warehouse_df", warehouse_df, WAREHOUSE_REQUIRED),
        ):
            if df is None:
                raise ValueError(f"{name} must not be None")
            missing = [c for c in req if c not in df.columns]
            if missing:
                raise ValueError(f"{name} is missing columns: {missing}")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.integrated_df = None
        self.processed_df = None

    # -------------------------------------------------------- integration/cleanse
    def data_integration(self):
        """Join store, sales and warehouse tables, filter, cleanse and deduplicate."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data first.")

        store = self.store_df.copy()
        sales = self.sales_df.copy()
        wh = self.warehouse_df.copy()

        # Missing value handling for brand names.
        brand = store["brand_name"].astype("object")
        empty_mask = brand.isna() | (brand.astype(str).str.strip() == "")
        store["brand_name"] = brand.where(~empty_mask, DEFAULT_BRAND)

        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store["a_value_type"] = store["a_value_type"].astype(str).str.strip()
        store["private_domain_type"] = store["private_domain_type"].astype(str).str.strip()

        # Conditional filtering on stores.
        store = store[
            (store["a_value_type"] == HIGH_VALUE_TYPE)
            & (store["private_domain_type"].isin(ALLOWED_DOMAIN_TYPES))
        ]

        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        # Multi-table join.
        df = sales.merge(store, on="store_key", how="inner")
        df = df.merge(wh.drop_duplicates(subset=["biz_id"]), on="biz_id", how="inner")

        # Missing amounts removed.
        df = df.dropna(subset=["amount", "trans_date"])

        # Outlier filtering: non-positive amounts or transactions before opening.
        df = df[(df["amount"] > 0) & (df["trans_date"] >= df["opening_date"])]

        # Deduplication: keep latest record per (biz_id, trans_date, store_id).
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        df = df.sort_values(["store_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.integrated_df = df
        return df.copy()

    # ------------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """Compute recency (days), frequency (monthly transactions), monetary (monthly amount)."""
        now = datetime.now()
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        g = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        g["recency"] = (now - g["last_date"]).dt.days.clip(lower=0).astype(int)
        months = ((g["last_date"] - g["first_date"]).dt.days / 30.0).clip(lower=1.0)
        g["frequency"] = g["txn_count"] / months
        g["monetary"] = g["total_amount"] / months
        return g[RFM_COLUMNS].reset_index(drop=True)

    # ---------------------------------------------------- STL decomposition
    def time_series_decomposition(self, df):
        """Apply STL-style decomposition to each store's monthly transaction amount."""
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.groupby(g["trans_date"].dt.to_period("M"))["amount"].sum().sort_index()
            full_idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            y = monthly.reindex(full_idx, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, resid = _stl_decompose(y, period=12)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(resid[-1]),
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store with Growth / Stable / Potential High Value."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        m = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]] if not decomp_df.empty
            else pd.DataFrame(columns=["store_id", "trend"]),
            on="store_id",
            how="left",
        )
        m["trend"] = pd.to_numeric(m["trend"], errors="coerce").fillna(0.0)
        m["monetary"] = pd.to_numeric(m["monetary"], errors="coerce").fillna(0.0)

        denom = np.maximum(np.abs(m["monetary"].to_numpy(dtype=float)), 1.0)
        rel = m["trend"].to_numpy(dtype=float) / denom

        tags = np.where(
            rel > TREND_BAND,
            "Growth High Value",
            np.where(rel >= -TREND_BAND, "Stable High Value", "Potential High Value"),
        )
        m["value_tag"] = tags
        return m[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------ segmentation
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment name to RFM metrics."""
        d = rfm_df.copy()
        if d.empty:
            for c in ["R_score", "F_score", "M_score", "segment"]:
                d[c] = pd.Series(dtype=object)
            return d

        t = self.thresholds
        rec = pd.to_numeric(d["recency"], errors="coerce").to_numpy(dtype=float)
        freq = pd.to_numeric(d["frequency"], errors="coerce").to_numpy(dtype=float)
        mon = pd.to_numeric(d["monetary"], errors="coerce").to_numpy(dtype=float)

        r_score = np.where(rec <= t["recency"]["high"], 3,
                           np.where(rec <= t["recency"]["mid"], 2, 1))
        f_score = np.where(freq >= t["frequency"]["high"], 3,
                           np.where(freq >= t["frequency"]["mid"], 2, 1))
        m_score = np.where(mon >= t["monetary"]["high"], 3,
                           np.where(mon >= t["monetary"]["mid"], 2, 1))

        d["R_score"] = r_score.astype(int)
        d["F_score"] = f_score.astype(int)
        d["M_score"] = m_score.astype(int)

        keys = zip(d["R_score"] == 3, d["F_score"] == 3, d["M_score"] == 3)
        d["segment"] = [SEGMENT_NAMES[k] for k in keys]
        return d

    # ------------------------------------------------------------- statistics
    def segment_statistics(self, df=None):
        """Store count and amount contribution proportions per segment type."""
        src = self.processed_df if df is None else df
        if src is None or src.empty:
            return pd.DataFrame(columns=SEGMENT_STAT_COLUMNS)

        total_stores = src["store_id"].nunique()
        total_amount = float(pd.to_numeric(src["amount"], errors="coerce").sum())

        g = src.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            total_amount=("amount", "sum"),
        ).reset_index()
        g["store_count_proportion"] = g["store_count"] / max(total_stores, 1)
        g["amount_contribution_proportion"] = g["total_amount"] / (total_amount if total_amount else 1.0)
        return g[SEGMENT_STAT_COLUMNS].sort_values("store_count", ascending=False).reset_index(drop=True)

    # ----------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; return one row per transaction with analytics columns."""
        df = self.data_integration()
        if df.empty:
            empty_cols = list(df.columns) + [
                "recency", "frequency", "monetary", "segment", "value_tag", "detail_link"
            ]
            self.processed_df = pd.DataFrame(columns=empty_cols)
            return self.processed_df.copy()

        rfm = self.calculate_rfm_metrics(df)
        decomp = self.time_series_decomposition(df)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        merged = df.merge(seg_cols, on="store_id", how="left")
        merged = merged.merge(tags, on="store_id", how="left")

        merged["trans_date"] = pd.to_datetime(merged["trans_date"])
        merged["detail_link"] = (
            "repo://" + merged["git_repo"].astype(str)
            + "/detail?store_id=" + merged["store_id"].astype(str)
            + "&date=" + merged["trans_date"].dt.strftime("%Y-%m-%d")
        )
        merged = merged.reset_index(drop=True)
        self.processed_df = merged
        return merged.copy()
