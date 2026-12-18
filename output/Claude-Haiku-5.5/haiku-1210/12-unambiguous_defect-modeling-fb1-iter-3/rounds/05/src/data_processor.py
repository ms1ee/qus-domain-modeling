"""Data integration, cleansing, feature engineering, RFM segmentation and STL decomposition."""
import copy
from datetime import datetime

import numpy as np
import pandas as pd

# Private domain types that are NOT relevant (excluded by the store filter).
# Any other non-null private domain type is treated as relevant.
NON_RELEVANT_PRIVATE_DOMAIN_TYPES = [
    "Offline Only",
]
HIGH_VALUE_LABEL = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
UNKNOWN_REPO_NAME = "UNKNOWN"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
STL_PERIOD = 12

# Configurable industry-style thresholds.
# recency: days since last transaction (lower is better)
# frequency: average monthly transactions (higher is better)
# monetary: average monthly transaction amount (higher is better)
RFM_THRESHOLDS = {
    "recency": {"high": 90, "medium": 180},
    "frequency": {"high": 0.5, "medium": 0.3},
    "monetary": {"high": 1000.0, "medium": 400.0},
}

# Keys are (R is high, F is high, M is high).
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

GROWTH_TAG = "Growth High Value"
STABLE_TAG = "Stable High Value"
POTENTIAL_TAG = "Potential High Value"
GROWTH_RATIO = 1.05
STABLE_RATIO = 0.90

# Only the fields needed for joins and metrics are mandatory.
# Descriptive or filtering fields are optional and handled when absent.
REQUIRED_COLUMNS = {
    "store": ["store_key", "store_id"],
    "sales": ["store_key", "biz_id", "trans_date", "amount"],
    "warehouse": ["biz_id", "git_repo"],
}
OPTIONAL_STORE_COLUMNS = ["brand_name", "org_path", "private_domain_type",
                          "a_value_type", "opening_date"]

PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


def _loess(y, span):
    """Local linear LOESS smoother with tricube weights; returns fitted values."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return y.copy()
    if n <= 2:
        return np.full(n, y.mean())
    k = max(2, min(int(span), n))
    x = np.arange(n, dtype=float)
    fitted = np.empty(n)
    for i in range(n):
        dist = np.abs(x - i)
        idx = np.argsort(dist, kind="stable")[:k]
        d = dist[idx]
        h = d.max() + 1.0
        w = (1.0 - (d / h) ** 3) ** 3
        if not np.isfinite(w).all() or w.sum() <= 0:
            fitted[i] = y[idx].mean()
            continue
        sw = np.sqrt(w)
        X = np.column_stack([np.ones(k), x[idx] - i])
        beta, *_ = np.linalg.lstsq(X * sw[:, None], y[idx] * sw, rcond=None)
        fitted[i] = beta[0]
    return fitted


def _odd(value):
    value = int(value)
    return value if value % 2 == 1 else value + 1


def _stl_decompose(y, period=STL_PERIOD, inner_iter=2):
    """Simplified additive STL decomposition (LOESS-based) using numpy only.

    Returns (trend, seasonal, residual) arrays of the same length as y.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return y.copy(), y.copy(), y.copy()

    if n < 2 * period:
        trend = _loess(y, span=_odd(max(3, min(n, n // 2 + 1))))
        seasonal = np.zeros(n)
        residual = y - trend
        return trend, seasonal, residual

    trend_span = min(_odd(23), n if n % 2 == 1 else n - 1)
    trend_span = max(3, trend_span)
    seasonal = np.zeros(n)
    trend = np.zeros(n)
    positions = np.arange(n) % period
    for _ in range(inner_iter):
        deseasonal = y - seasonal
        trend = _loess(deseasonal, span=trend_span)
        detrended = y - trend
        cycle = np.array([detrended[positions == p].mean() for p in range(period)])
        cycle = cycle - cycle.mean()
        seasonal = cycle[positions]
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _score(values, high_cut, medium_cut, higher_is_better):
    v = np.asarray(values, dtype=float)
    if higher_is_better:
        return np.where(v >= high_cut, 3, np.where(v >= medium_cut, 2, 1)).astype(int)
    return np.where(v <= high_cut, 3, np.where(v <= medium_cut, 2, 1)).astype(int)


class DataProcessor:
    """Loads simulated tables and runs the cleansing, analysis and labeling pipeline."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self.rfm_thresholds = copy.deepcopy(RFM_THRESHOLDS)
        self.stl_period = STL_PERIOD

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        for name, df, key in (("store", store_df, "store"),
                              ("sales", sales_df, "sales"),
                              ("warehouse", warehouse_df, "warehouse")):
            if df is None:
                raise ValueError(f"{name} table is None")
            missing = [c for c in REQUIRED_COLUMNS[key] if c not in df.columns]
            if missing:
                raise ValueError(f"{name} table is missing columns: {missing}")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _ensure_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration/cleanse
    def data_integration(self):
        """Cleanse, filter and join the loaded tables. Returns all joined columns."""
        self._ensure_loaded()

        # Store dimension: fill missing brand names, keep high-value relevant stores.
        present = set(self._store_df.columns)
        stores = self._store_df.copy()
        for col in OPTIONAL_STORE_COLUMNS:
            if col not in stores.columns:
                stores[col] = None

        brand = stores["brand_name"].astype("object")
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.where(~blank, DEFAULT_BRAND_NAME)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        mask = pd.Series(True, index=stores.index)
        if "a_value_type" in present:
            mask &= stores["a_value_type"].astype(str).str.strip().eq(HIGH_VALUE_LABEL)
        if "private_domain_type" in present:
            has_type = stores["private_domain_type"].notna()
            is_relevant = ~stores["private_domain_type"].isin(NON_RELEVANT_PRIVATE_DOMAIN_TYPES)
            mask &= has_type & is_relevant
        stores = stores[mask]
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: remove NULL amounts, non-positive amounts, invalid dates.
        sales = self._sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales[sales["amount"].notna() & sales["trans_date"].notna()]
        sales = sales[sales["amount"] > 0]

        # Join store dimension and sales detail on store_key.
        merged = sales.merge(stores, on="store_key", how="inner")
        # Outlier: transaction earlier than the store opening date (when known).
        if "opening_date" in present:
            merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Link with warehouse information on biz_id; keep sales even if the
        # warehouse record is missing.
        warehouse = self._warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(UNKNOWN_REPO_NAME)

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        now = pd.Timestamp(datetime.now())

        records = []
        for store_id, grp in data.groupby("store_id"):
            first = grp["trans_date"].min()
            last = grp["trans_date"].max()
            recency = max(int((now - last).days), 0)
            months = max((last - first).days / 30.0, 1.0)
            frequency = len(grp) / months
            monetary = float(grp["amount"].sum()) / months
            records.append({
                "store_id": store_id,
                "recency": recency,
                "frequency": float(frequency),
                "monetary": float(monetary),
            })
        return pd.DataFrame(records, columns=columns)

    # ---------------------------------------------------- STL decomposition
    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual (latest month values)."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        data["month"] = data["trans_date"].dt.to_period("M")

        records = []
        for store_id, grp in data.groupby("store_id"):
            monthly = grp.groupby("month")["amount"].sum()
            index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(index).fillna(0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(series, period=self.stl_period)
            records.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(records, columns=columns)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store: store_id, value_tag."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan

        trend = base["trend"].fillna(0.0).astype(float)
        monetary = base["monetary"].fillna(0.0).astype(float)
        positive_monetary = monetary.where(monetary > 0, np.nan)
        trend_ratio = (trend / positive_monetary).fillna(0.0)

        conditions = [
            trend_ratio >= GROWTH_RATIO,
            trend_ratio >= STABLE_RATIO,
        ]
        choices = [GROWTH_TAG, STABLE_TAG]
        tags = np.select(conditions, choices, default=POTENTIAL_TAG)
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------ RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment columns."""
        result = rfm_df.copy()
        th = self.rfm_thresholds
        result["R_score"] = _score(result["recency"], th["recency"]["high"],
                                   th["recency"]["medium"], higher_is_better=False)
        result["F_score"] = _score(result["frequency"], th["frequency"]["high"],
                                   th["frequency"]["medium"], higher_is_better=True)
        result["M_score"] = _score(result["monetary"], th["monetary"]["high"],
                                   th["monetary"]["medium"], higher_is_better=True)
        segments = [
            SEGMENT_NAMES[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(result["R_score"], result["F_score"], result["M_score"])
        ]
        result["segment"] = segments
        return result.reset_index(drop=True)

    # -------------------------------------------------------------- helpers
    @staticmethod
    def _build_detail_link(git_repo, store_id, date_str):
        return f"git://{git_repo}/stores/{store_id}/transactions/{date_str}"

    # ------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        columns = list(integrated.columns) + PROCESSED_EXTRA_COLUMNS
        if integrated.empty:
            return pd.DataFrame(columns=columns)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        result = integrated.merge(rfm[["store_id", "recency", "frequency", "monetary"]],
                                  on="store_id", how="left")
        result = result.merge(segmented[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags[["store_id", "value_tag"]], on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_strings = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            self._build_detail_link(repo, store, date)
            for repo, store, date in zip(result["git_repo"], result["store_id"], date_strings)
        ]
        result = result.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return result.reset_index(drop=True)
