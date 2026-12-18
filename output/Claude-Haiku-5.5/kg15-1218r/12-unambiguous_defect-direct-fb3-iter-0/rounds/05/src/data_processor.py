"""Data integration, cleansing, feature engineering, RFM segmentation and STL analytics."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
UNKNOWN_BRAND = "Unknown Brand"
# Relevant private domain types (all standard private domain channels are relevant).
RELEVANT_PRIVATE_DOMAIN_TYPES = [
    "Mini Program",
    "Official Account",
    "Enterprise WeChat",
    "Community Group",
    "Livestream Room",
]
SEASONAL_PERIOD = 12

# Fixed industry-style thresholds (used when rfm_thresholds is configured explicitly).
# recency: days since last transaction, smaller is better.
# frequency: average monthly transaction count.
# monetary: average monthly transaction amount.
DEFAULT_RFM_THRESHOLDS = {
    "recency_days": {"high": 60.0, "mid": 180.0},
    "frequency": {"high": 1.0, "mid": 0.5},
    "monetary": {"high": 1000.0, "mid": 400.0},
}

# Key = R_high*4 + F_high*2 + M_high*1 (a dimension is "high" only at score 3)
SEGMENT_BY_CODE = {
    7: "High-Value Customer",
    3: "Important Retention Customer",
    5: "Important Development Customer",
    1: "Important Recovery Customer",
    6: "General Value Customer",
    2: "General Retained Customer",
    4: "General Development Customer",
    0: "General New Customer",
}
SEGMENT_NAMES = list(SEGMENT_BY_CODE.values())

REQUIRED_STORE_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date",
]
REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
PROCESSED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "biz_id", "git_repo", "trans_date", "amount",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


# ---------------------------------------------------------------- helpers
def _wls_fit_at(x, y, w, x0):
    """Weighted linear regression evaluated at x0."""
    sw = w.sum()
    if sw <= 0:
        return float(np.mean(y))
    mx = np.dot(w, x) / sw
    my = np.dot(w, y) / sw
    dx = x - mx
    sxx = np.dot(w, dx * dx)
    sxy = np.dot(w, dx * (y - my))
    slope = sxy / sxx if sxx > 1e-12 else 0.0
    return float(my + slope * (x0 - mx))


def _loess(x, y, frac):
    """Local linear regression with tricube weights (LOESS)."""
    n = len(x)
    if n == 0:
        return np.empty(0)
    if n < 3:
        return np.full(n, float(np.mean(y)))
    k = min(n, max(3, int(np.ceil(frac * n))))
    out = np.empty(n)
    for i in range(n):
        d = np.abs(x - x[i])
        h = np.partition(d, k - 1)[k - 1]
        if h <= 0:
            w = np.ones(n)
        else:
            u = d / h
            w = np.where(u < 1.0, (1.0 - u ** 3) ** 3, 0.0)
            if w.sum() <= 0:
                w = np.ones(n)
        out[i] = _wls_fit_at(x, y, w, x[i])
    return out


def _stl_decompose(y, period=SEASONAL_PERIOD, inner_iter=2):
    """Simplified STL decomposition (Loess-based) using numpy only.

    Returns dict with 'trend', 'seasonal', 'residual' arrays.
    Series shorter than two periods are decomposed into trend + residual only.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    x = np.arange(n, dtype=float)
    trend_frac = min(1.0, 18.0 / n)
    seasonal = np.zeros(n)
    if n < 2 * period:
        trend = _loess(x, y, trend_frac)
    else:
        trend = np.zeros(n)
        for _ in range(inner_iter):
            detrended = y - trend
            cycle = np.zeros(n)
            for k in range(period):
                idx = np.arange(k, n, period)
                cycle[idx] = _loess(idx.astype(float), detrended[idx],
                                    min(1.0, 7.0 / len(idx)))
            low = _loess(x, cycle, min(1.0, (period + 2.0) / n))
            seasonal = cycle - low
            trend = _loess(x, y - seasonal, trend_frac)
    residual = y - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def _percentile_tier(values, higher_is_better):
    """Score 1-3 by rank tertile; 3 = best tier."""
    s = pd.Series(np.asarray(values, dtype=float))
    n = len(s)
    if n == 0:
        return np.empty(0, dtype=int)
    rank = s.rank(method="first", ascending=higher_is_better)
    score = np.ceil(rank.to_numpy() / n * 3.0)
    return np.clip(score, 1, 3).astype(int)


def _build_detail_link(df):
    """Repository URI referring to the warehouse, the store and the transaction date."""
    git = df["git_repo"].fillna("unknown-warehouse").astype(str)
    store = df["store_id"].astype(str)
    dates = pd.to_datetime(df["trans_date"]).dt.strftime("%Y-%m-%d")
    return "repo://" + git + "/" + store + "/" + dates


class DataProcessor:
    """Runs the integration, cleansing, feature engineering and analytics pipeline."""

    def __init__(self, rfm_thresholds=None):
        # None -> data-driven tertile scoring; dict -> fixed configurable thresholds
        if rfm_thresholds is None:
            self.rfm_thresholds = None
        else:
            self.rfm_thresholds = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
            for dim, cfg in rfm_thresholds.items():
                self.rfm_thresholds.setdefault(dim, {}).update(cfg)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        for name, df, cols in (
            ("store_df", store_df, REQUIRED_STORE_COLUMNS),
            ("sales_df", sales_df, REQUIRED_SALES_COLUMNS),
            ("warehouse_df", warehouse_df, REQUIRED_WAREHOUSE_COLUMNS),
        ):
            missing = [c for c in cols if c not in df.columns]
            if missing:
                raise ValueError(f"{name} is missing columns: {missing}")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.processed_df = None

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data has not been loaded; call load_data() first.")

    @staticmethod
    def _normalize_transactions(df):
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        return d.dropna(subset=["store_id", "trans_date", "amount"])

    # ------------------------------------------------- integration (join + filter + cleanse)
    def data_integration(self):
        """Join the loaded tables, keep only high-value stores with relevant private domain
        types, apply cleansing, and add the data detail link column."""
        self._require_loaded()

        stores = self.store_df.copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES))
        ]

        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        # Multi-table join: sales <-> stores via store_key, sales <-> warehouse via biz_id
        joined = sales.merge(stores, on="store_key", how="inner")
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        joined = joined.merge(warehouse, on="biz_id", how="left")
        if joined.empty:
            joined["detail_link"] = pd.Series(dtype=object)
            return joined.reset_index(drop=True)

        cleaned = self.cleanse_data(joined)
        cleaned["detail_link"] = _build_detail_link(cleaned).values
        return cleaned.reset_index(drop=True)

    # ------------------------------------------------------- cleansing
    def cleanse_data(self, df):
        """Missing value handling, outlier filtering and composite-key deduplication."""
        out = df.copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"], errors="coerce")
        out["opening_date"] = pd.to_datetime(out["opening_date"], errors="coerce")
        out["amount"] = pd.to_numeric(out["amount"], errors="coerce")

        # Missing value handling
        brand = out["brand_name"]
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        out.loc[blank, "brand_name"] = UNKNOWN_BRAND
        out = out.dropna(subset=["amount"])

        # Outlier filtering
        out = out.dropna(subset=["trans_date", "opening_date"])
        out = out[(out["amount"] > 0) & (out["trans_date"] >= out["opening_date"])]

        # Deduplication on composite key, keeping the latest transaction record
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        return out.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)

    # ----------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency and monetary (per month)."""
        d = self._normalize_transactions(df)
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        now = pd.Timestamp(datetime.now())
        agg = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        )
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0)
        frequency = agg["txn_count"] / months
        monetary = agg["total_amount"] / months
        return pd.DataFrame({
            "store_id": agg.index,
            "recency": recency.values.astype(float),
            "frequency": frequency.values.astype(float),
            "monetary": monetary.values.astype(float),
        }, columns=RFM_COLUMNS)

    # ------------------------------------------------------- STL decomposition
    def time_series_decomposition(self, df):
        """STL decomposition of each store's monthly transaction amount.

        Output per store: last trend, seasonal and residual values.
        """
        d = self._normalize_transactions(df)
        rows = []
        for store_id, sub in d.groupby("store_id"):
            months = sub["trans_date"].dt.to_period("M")
            monthly = sub.groupby(months)["amount"].sum()
            full = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full, fill_value=0.0).to_numpy(dtype=float)
            comp = _stl_decompose(series)
            rows.append({
                "store_id": store_id,
                "trend": float(comp["trend"][-1]),
                "seasonal": float(comp["seasonal"][-1]),
                "residual": float(comp["residual"][-1]),
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """value_tag per store from the STL trend level relative to average monthly amount."""
        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        monetary = merged["monetary"].astype(float)
        trend = merged["trend"].astype(float)
        ratio = np.where(monetary > 0, trend / monetary.where(monetary > 0, 1.0), 1.0)
        merged["value_tag"] = np.select(
            [ratio >= 1.15, ratio <= 0.85],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return merged[["store_id", "value_tag"]].reset_index(drop=True)

    # ------------------------------------------------------- RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3, 3 = best tier) and the 8-type segment column."""
        out = rfm_df.copy()
        rec = out["recency"].astype(float)
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        if self.rfm_thresholds is None:
            r_score = _percentile_tier(rec, higher_is_better=False)
            f_score = _percentile_tier(freq, higher_is_better=True)
            m_score = _percentile_tier(mon, higher_is_better=True)
        else:
            t = self.rfm_thresholds
            r_cfg, f_cfg, m_cfg = t["recency_days"], t["frequency"], t["monetary"]
            r_score = np.where(rec <= r_cfg["high"], 3,
                               np.where(rec <= r_cfg["mid"], 2, 1)).astype(int)
            f_score = np.where(freq >= f_cfg["high"], 3,
                               np.where(freq >= f_cfg["mid"], 2, 1)).astype(int)
            m_score = np.where(mon >= m_cfg["high"], 3,
                               np.where(mon >= m_cfg["mid"], 2, 1)).astype(int)

        out["R_score"] = np.asarray(r_score, dtype=int)
        out["F_score"] = np.asarray(f_score, dtype=int)
        out["M_score"] = np.asarray(m_score, dtype=int)

        code = (
            (out["R_score"] == 3).astype(int) * 4
            + (out["F_score"] == 3).astype(int) * 2
            + (out["M_score"] == 3).astype(int) * 1
        )
        out["segment"] = code.map(SEGMENT_BY_CODE)
        return out

    def segment_statistics(self, df=None):
        """Store-count and transaction-amount proportions per segment type."""
        src = self.processed_df if df is None else df
        cols = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if src is None or src.empty:
            return pd.DataFrame(columns=cols)
        per = src.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reindex(SEGMENT_NAMES, fill_value=0)
        total_stores = per["store_count"].sum()
        total_amount = per["amount_total"].sum()
        per["store_ratio"] = per["store_count"] / total_stores if total_stores else 0.0
        per["amount_ratio"] = per["amount_total"] / total_amount if total_amount else 0.0
        per.index.name = "segment"
        return per.reset_index()[cols]

    # ---------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        joined = self.data_integration()
        if joined.empty:
            self.processed_df = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self.processed_df

        rfm = self.calculate_rfm_metrics(joined)
        decomp = self.time_series_decomposition(joined)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        metrics = segmented[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = joined.merge(metrics, on="store_id", how="inner")
        result = result.merge(tags, on="store_id", how="inner")
        result["detail_link"] = _build_detail_link(result).values
        result = result.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self.processed_df = result[PROCESSED_COLUMNS]
        return self.processed_df
