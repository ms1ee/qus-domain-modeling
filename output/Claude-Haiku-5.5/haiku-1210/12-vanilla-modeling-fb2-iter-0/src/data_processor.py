"""Data cleansing, feature engineering, RFM segmentation and STL-based analytics."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
UNKNOWN_BRAND = "Unknown Brand"
DETAIL_LINK_TEMPLATE = "repo://{git_repo}/detail?store_id={store_id}&date={trans_date}"

# Configurable industry thresholds used to score each RFM dimension (3 = high, 2 = medium, 1 = low).
DEFAULT_RFM_THRESHOLDS = {
    "recency_days": {"high": 30, "medium": 90},   # lower is better
    "frequency": {"high": 1.0, "medium": 0.5},    # avg monthly transactions, higher is better
    "monetary": {"high": 1000.0, "medium": 300.0},  # avg monthly amount, higher is better
}

# Keys are (R is high, F is high, M is high).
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
SEGMENT_NAMES = list(SEGMENT_MAP.values())
TIER_LABELS = {3: "High", 2: "Medium", 1: "Low"}

GROWTH_RATIO = 1.1       # trend / monthly monetary at or above this -> Growth High Value
POTENTIAL_RATIO = 0.9    # trend / monthly monetary at or below this -> Potential High Value
STL_PERIOD = 12
MIN_STL_POINTS = 4

STORE_REQUIRED = [
    "store_key", "store_id", "brand_name", "org_path",
    "private_domain_type", "a_value_type", "opening_date",
]
SALES_REQUIRED = ["store_key", "store_id", "biz_id", "trans_date", "amount"]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
STATS_COLUMNS = [
    "segment", "store_count", "store_count_proportion",
    "amount_total", "amount_contribution_proportion",
]


# ---------------------------------------------------------------------- #
# Helper functions
# ---------------------------------------------------------------------- #
def _score_dimension(values, high_cut, medium_cut, higher_is_better=True):
    """Map metric values to 3 (high), 2 (medium) or 1 (low)."""
    v = np.asarray(values, dtype=float)
    if higher_is_better:
        scores = np.where(v >= high_cut, 3, np.where(v >= medium_cut, 2, 1))
    else:
        scores = np.where(v <= high_cut, 3, np.where(v <= medium_cut, 2, 1))
    return scores.astype(int)


def _loess_smooth(x, y, k):
    """Local linear LOESS smoothing with tricube weights using k nearest neighbours."""
    n = len(x)
    out = np.empty(n, dtype=float)
    for i in range(n):
        dist = np.abs(x - x[i])
        idx = np.argsort(dist, kind="stable")[:k]
        d = dist[idx]
        bandwidth = d.max() * 1.0001 + 1e-9
        u = d / bandwidth
        w = (1.0 - u ** 3) ** 3
        sw = np.sqrt(w)
        X = np.column_stack([np.ones(len(idx)), x[idx] - x[i]])
        beta = np.linalg.lstsq(X * sw[:, None], y[idx] * sw, rcond=None)[0]
        out[i] = beta[0]
    return out


def _stl_decompose(y, period, inner_iterations=2):
    """Simplified STL: alternating cycle-subseries seasonal estimation and LOESS trend."""
    n = len(y)
    x = np.arange(n, dtype=float)
    window = min(n, max(3, 2 * period + 1))
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner_iterations):
        detrended = y - trend
        cycle = np.array([detrended[p::period].mean() for p in range(period)])
        cycle = cycle - cycle.mean()
        seasonal = cycle[np.arange(n) % period]
        trend = _loess_smooth(x, y - seasonal, window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _last_components(series):
    """Return (trend, seasonal, residual) for the latest point of a monthly series."""
    n = len(series)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < MIN_STL_POINTS:
        trend = float(np.mean(series))
        return trend, 0.0, float(series[-1] - trend)
    period = STL_PERIOD if n >= 2 * STL_PERIOD else n // 2
    trend, seasonal, residual = _stl_decompose(series, period)
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


def compute_segment_statistics(df):
    """Store count and amount contribution proportions for each segment type."""
    if df is None or df.empty:
        return pd.DataFrame(columns=STATS_COLUMNS)

    stores = df[["store_id", "segment"]].drop_duplicates(subset=["store_id"])
    store_counts = stores.groupby("segment")["store_id"].nunique()
    amount_totals = df.groupby("segment")["amount"].sum()
    total_stores = stores["store_id"].nunique()
    total_amount = float(df["amount"].sum())

    rows = []
    for seg in SEGMENT_NAMES:
        if seg not in store_counts.index:
            continue
        count = int(store_counts[seg])
        amount = float(amount_totals.get(seg, 0.0))
        rows.append(
            {
                "segment": seg,
                "store_count": count,
                "store_count_proportion": round(count / total_stores, 4) if total_stores else 0.0,
                "amount_total": round(amount, 2),
                "amount_contribution_proportion": round(amount / total_amount, 4) if total_amount else 0.0,
            }
        )
    return pd.DataFrame(rows, columns=STATS_COLUMNS)


# ---------------------------------------------------------------------- #
# Main processor
# ---------------------------------------------------------------------- #
class DataProcessor:
    """Runs integration, cleansing, feature engineering, segmentation and tagging."""

    def __init__(self, rfm_thresholds=None):
        base = DEFAULT_RFM_THRESHOLDS if rfm_thresholds is None else rfm_thresholds
        self.rfm_thresholds = copy.deepcopy(base)
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables (copies are kept internally)."""
        for name, df, required in (
            ("store_df", store_df, STORE_REQUIRED),
            ("sales_df", sales_df, SALES_REQUIRED),
            ("warehouse_df", warehouse_df, WAREHOUSE_REQUIRED),
        ):
            if df is None:
                raise ValueError(f"{name} must not be None")
            missing = [c for c in required if c not in df.columns]
            if missing:
                raise ValueError(f"{name} is missing columns: {missing}")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded; call load_data first")

        # Store dimension: fill brand names, filter High Value stores and allowed domains.
        stores = self._store_df.copy()
        brand = stores["brand_name"].astype("object")
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = np.where(blank, UNKNOWN_BRAND, brand)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[
            (stores["a_value_type"].astype(str).str.strip() == HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        ]
        stores = stores.drop_duplicates(subset=["store_key"])

        # Sales detail: remove NULL amounts and invalid dates.
        sales = self._sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales = sales[sales["trans_date"].notna()]
        # store_id is taken from the store dimension table.
        sales = sales.drop(columns=["store_id"], errors="ignore")

        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"])

        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering.
        merged = merged[(merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])]

        # Deduplication on composite key, keeping the first row after descending sort.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """One row per store: recency (days), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        grouped = data.groupby("store_id").agg(
            last=("trans_date", "max"),
            first=("trans_date", "min"),
            n=("amount", "size"),
            total=("amount", "sum"),
        ).reset_index()

        months = ((grouped["last"] - grouped["first"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - grouped["last"]).dt.days.clip(lower=0).astype(int)

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.values,
                "frequency": (grouped["n"] / months).astype(float).values,
                "monetary": (grouped["total"] / months).astype(float).values,
            },
            columns=RFM_COLUMNS,
        )

    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """STL decomposition of each store's monthly transaction amount.

        Returns one row per store with the trend, seasonal and residual components
        at the latest month.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, grp in data.groupby("store_id", sort=True):
            monthly = grp.assign(month=grp["trans_date"].dt.to_period("M")).groupby("month")["amount"].sum()
            full = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _last_components(series)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary level with the STL trend to produce value_tag per store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan
        monetary = base["monetary"].to_numpy(dtype=float)
        trend = base["trend"].fillna(base["monetary"]).to_numpy(dtype=float)
        ratio = np.divide(trend, monetary, out=np.ones_like(trend), where=monetary > 0)

        tags = np.select(
            [ratio >= GROWTH_RATIO, ratio <= POTENTIAL_RATIO],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags}, columns=TAG_COLUMNS)

    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into 1-3 and assign one of the 8 segment types."""
        out = rfm_df.copy().reset_index(drop=True)
        t = self.rfm_thresholds

        out["R_score"] = _score_dimension(
            out["recency"], t["recency_days"]["high"], t["recency_days"]["medium"], higher_is_better=False
        )
        out["F_score"] = _score_dimension(
            out["frequency"], t["frequency"]["high"], t["frequency"]["medium"], higher_is_better=True
        )
        out["M_score"] = _score_dimension(
            out["monetary"], t["monetary"]["high"], t["monetary"]["medium"], higher_is_better=True
        )
        out["R_tier"] = out["R_score"].map(TIER_LABELS)
        out["F_tier"] = out["F_score"].map(TIER_LABELS)
        out["M_tier"] = out["M_score"].map(TIER_LABELS)

        r_high = (out["R_score"] == 3).to_numpy()
        f_high = (out["F_score"] == 3).to_numpy()
        m_high = (out["M_score"] == 3).to_numpy()
        out["segment"] = [
            SEGMENT_MAP[(bool(r), bool(f), bool(m))] for r, f, m in zip(r_high, f_high, m_high)
        ]
        return out

    # ------------------------------------------------------------------ #
    def segment_statistics(self, processed_df):
        """Store count and amount contribution proportion per segment type."""
        return compute_segment_statistics(processed_df)

    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=list(df.columns) + PROCESSED_EXTRA_COLUMNS)

        df["trans_date"] = pd.to_datetime(df["trans_date"])
        metric_src = df[["store_id", "trans_date", "amount"]]

        rfm = self.calculate_rfm_metrics(metric_src)
        decomp = self.time_series_decomposition(metric_src)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        seg_cols = segmented[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = df.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["value_tag"] = result["value_tag"].fillna("Stable High Value")
        result = result.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        result = result.reset_index(drop=True)

        date_strs = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            DETAIL_LINK_TEMPLATE.format(git_repo=repo, store_id=sid, trans_date=d)
            for repo, sid, d in zip(result["git_repo"], result["store_id"], date_strs)
        ]
        return result
