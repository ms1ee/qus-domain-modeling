"""Data integration, cleansing, feature engineering, RFM segmentation and
time-series decomposition for high-value store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
UNKNOWN_BRAND = "Unknown Brand"
UNKNOWN_WAREHOUSE = "Unknown Warehouse"
DETAIL_BASE_URL = "https://simulated-data.local/store"

STL_PERIOD = 12
STL_TREND_FRAC = 0.6
STL_SEASONAL_FRAC = 0.75
GROWTH_RATIO = 1.1
STABLE_LOWER_RATIO = 0.9
ACTIVE_RECENCY_DAYS = 90

# Configurable RFM thresholds. A cutoff of None means it is derived from the
# data as tertiles (1/3 and 2/3 quantiles).
#   recency  : days since last transaction, lower is better
#   frequency: average monthly transaction count, higher is better
#   monetary : average monthly transaction amount, higher is better
RFM_THRESHOLDS = {
    "recency": {"high_cutoff": 30.0, "low_cutoff": 90.0},
    "frequency": {"high_cutoff": 4.0, "low_cutoff": 2.0},
    "monetary": {"high_cutoff": None, "low_cutoff": None},
}

# Key: (R is high, F is high, M is high). A dimension is "high" only at score 3.
SEGMENT_NAMES = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}
SEGMENT_ORDER = list(SEGMENT_NAMES.values())

INTEGRATED_COLUMNS = [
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
]

PROCESSED_COLUMNS = INTEGRATED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


# ---------------------------------------------------------------------- #
# Numerical helpers (STL-style decomposition implemented with numpy only)
# ---------------------------------------------------------------------- #
def _loess_1d(x, y, x_out, frac, weights=None):
    """Local weighted linear regression (tricube kernel)."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    x_out = np.asarray(x_out, dtype=float)
    n = len(x)
    if n == 0:
        return np.zeros(len(x_out))
    if n == 1:
        return np.full(len(x_out), y[0])
    k = min(n, max(2, int(np.ceil(frac * n))))
    w_base = np.ones(n) if weights is None else np.asarray(weights, dtype=float)
    out = np.empty(len(x_out))
    for j, x0 in enumerate(x_out):
        d = np.abs(x - x0)
        h = max(np.partition(d, k - 1)[k - 1], 1e-9)
        w = np.clip(1.0 - (d / h) ** 3, 0.0, None) ** 3 * w_base
        sw = w.sum()
        if sw <= 0:
            out[j] = float(np.mean(y))
            continue
        xm = (w * x).sum() / sw
        ym = (w * y).sum() / sw
        sxx = (w * (x - xm) ** 2).sum()
        if sxx < 1e-12:
            out[j] = ym
        else:
            slope = (w * (x - xm) * (y - ym)).sum() / sxx
            out[j] = ym + slope * (x0 - xm)
    return out


def _bisquare_weights(resid):
    """Robustness weights used by the STL outer loop."""
    s = 6.0 * np.median(np.abs(resid))
    if s <= 1e-12:
        return np.ones_like(resid, dtype=float)
    u = resid / s
    return np.where(np.abs(u) < 1.0, (1.0 - u ** 2) ** 2, 0.0)


def _stl_components(y):
    """Simplified STL decomposition. Returns (trend, seasonal, residual) arrays."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 3:
        trend = np.full(n, float(y.mean()) if n else 0.0)
        return trend, np.zeros(n), y - trend

    t = np.arange(n, dtype=float)
    use_seasonal = n >= 2 * STL_PERIOD
    trend = np.full(n, float(y.mean()))
    seasonal = np.zeros(n)
    robust = np.ones(n)

    for _ in range(2):  # outer (robustness) loop
        for _ in range(2):  # inner loop
            detrended = y - trend
            if use_seasonal:
                cycle = np.zeros(n)
                for k in range(STL_PERIOD):
                    idx = np.arange(k, n, STL_PERIOD)
                    if len(idx) < 2:
                        cycle[idx] = detrended[idx].mean()
                        continue
                    cycle[idx] = _loess_1d(
                        idx,
                        detrended[idx],
                        idx,
                        frac=STL_SEASONAL_FRAC,
                        weights=robust[idx],
                    )
                low = pd.Series(cycle).rolling(
                    STL_PERIOD, center=True, min_periods=1
                ).mean().to_numpy()
                seasonal = cycle - low
            deseasonalised = y - seasonal
            trend = _loess_1d(t, deseasonalised, t, frac=STL_TREND_FRAC, weights=robust)
        resid = y - trend - seasonal
        robust = _bisquare_weights(resid)

    return trend, seasonal, y - trend - seasonal


def _resolve_cutoffs(dimension, series, lower_is_better):
    cfg = RFM_THRESHOLDS[dimension]
    high = cfg.get("high_cutoff")
    low = cfg.get("low_cutoff")
    if high is None or low is None:
        q_low = float(series.quantile(1.0 / 3.0))
        q_high = float(series.quantile(2.0 / 3.0))
        if lower_is_better:
            high, low = q_low, q_high
        else:
            high, low = q_high, q_low
    return float(high), float(low)


def _score(values, high, low, lower_is_better):
    values = np.asarray(values, dtype=float)
    if lower_is_better:
        return np.where(values <= high, 3, np.where(values <= low, 2, 1)).astype(int)
    return np.where(values >= high, 3, np.where(values >= low, 2, 1)).astype(int)


def compute_segment_statistics(df):
    """Store count and amount contribution proportions per segment type."""
    cols = [
        "segment",
        "store_count",
        "store_count_proportion",
        "amount_total",
        "amount_contribution_proportion",
    ]
    if df is None or df.empty or "segment" not in df.columns:
        return pd.DataFrame(columns=cols)

    store_seg = df[["store_id", "segment"]].drop_duplicates(subset=["store_id"])
    store_counts = store_seg.groupby("segment").size().reindex(SEGMENT_ORDER, fill_value=0)
    amounts = df.groupby("segment")["amount"].sum().reindex(SEGMENT_ORDER, fill_value=0.0)

    total_stores = float(store_counts.sum())
    total_amount = float(amounts.sum())
    stats = pd.DataFrame(
        {
            "segment": SEGMENT_ORDER,
            "store_count": store_counts.to_numpy(),
            "store_count_proportion": (
                store_counts.to_numpy() / total_stores if total_stores else 0.0
            ),
            "amount_total": amounts.to_numpy(),
            "amount_contribution_proportion": (
                amounts.to_numpy() / total_amount if total_amount else 0.0
            ),
        }
    )
    return stats[cols]


# ---------------------------------------------------------------------- #
class DataProcessor:
    """Runs the full cleansing / feature engineering / analysis pipeline."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._integrated = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self._sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self._warehouse_df = (
            warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        )
        self._integrated = None

    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join, cleanse, filter (High Value) and deduplicate the loaded tables."""
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        stores = self._store_df.copy()
        sales = self._sales_df.copy()
        warehouses = self._warehouse_df.copy()

        # Missing value handling: store dimension
        stores["brand_name"] = (
            stores["brand_name"]
            .replace(r"^\s*$", np.nan, regex=True)
            .fillna(UNKNOWN_BRAND)
        )
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores = stores[stores["a_value_type"] == HIGH_VALUE_TYPE]
        stores["store_key"] = pd.to_numeric(stores["store_key"], errors="coerce")
        stores = stores.dropna(subset=["store_key"])
        stores["store_key"] = stores["store_key"].astype("int64")
        stores = stores.drop_duplicates(subset=["store_key"])

        # Missing value handling: sales detail
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["store_key"] = pd.to_numeric(sales["store_key"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key"])
        sales["store_key"] = sales["store_key"].astype("int64")

        # Multi-table join: store dimension <-> sales detail via store_key
        store_cols = [
            "store_key",
            "store_id",
            "brand_name",
            "org_path",
            "private_domain_type",
            "a_value_type",
            "opening_date",
        ]
        dim = stores[store_cols].rename(columns={"store_id": "store_id_dim"})
        merged = sales.merge(dim, on="store_key", how="inner")
        # Store ID is taken from the store dimension table (joined via store_key);
        # fall back to the sales record's store_id only if the dimension lacks it.
        merged["store_id"] = merged["store_id_dim"].fillna(merged["store_id"])
        merged = merged.drop(columns=["store_id_dim"])

        # Outlier filtering
        merged = merged[
            (merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])
        ]

        # Multi-table join: sales detail <-> warehouse via biz_id
        warehouses = warehouses.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouses[["biz_id", "git_repo"]], on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(UNKNOWN_WAREHOUSE)

        # Deduplication on (biz_id, trans_date, store_id), keep latest by trans_date desc
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort")
        merged = merged.reset_index(drop=True)

        result = merged[INTEGRATED_COLUMNS].copy()
        self._integrated = result
        return result

    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Per-store recency, monthly frequency and monthly monetary metrics."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=cols)

        now = pd.Timestamp(datetime.now())
        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days.to_numpy()
        months = np.maximum(span_days / 30.0, 1.0)

        grouped["recency"] = (now - grouped["last_date"]).dt.days.astype(int)
        grouped["frequency"] = grouped["tx_count"].to_numpy(dtype=float) / months
        grouped["monetary"] = grouped["total_amount"].to_numpy(dtype=float) / months
        return grouped[cols]

    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.

        Returns one row per store with the latest trend, seasonal and residual values.
        """
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=cols)

        rows = []
        for store_id, group in data.groupby("store_id"):
            periods = group["trans_date"].dt.to_period("M")
            monthly = group.groupby(periods)["amount"].sum()
            full_idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_idx, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, resid = _stl_components(series)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(resid[-1]),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM metrics and STL trend into a high-value tag per store.

        ratio = trend / monetary. Active stores (recency <= 90 days) with
        ratio >= 1.1 are "Growth High Value", 0.9 <= ratio < 1.1 are
        "Stable High Value"; everything else is "Potential High Value".
        """
        cols = ["store_id", "trend", "seasonal", "residual", "value_tag"]
        if rfm_df is None or decomp_df is None or rfm_df.empty or decomp_df.empty:
            return pd.DataFrame(columns=cols)

        merged = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_df[["store_id", "trend", "seasonal", "residual"]],
            on="store_id",
            how="inner",
        )
        if merged.empty:
            return pd.DataFrame(columns=cols)

        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        recency = merged["recency"].to_numpy(dtype=float)
        safe_mon = np.where(monetary > 0, monetary, 1.0)
        ratio = np.where(monetary > 0, trend / safe_mon, 0.0)
        active = recency <= ACTIVE_RECENCY_DAYS

        conditions = [
            active & (ratio >= GROWTH_RATIO),
            active & (ratio >= STABLE_LOWER_RATIO),
        ]
        choices = ["Growth High Value", "Stable High Value"]
        merged["value_tag"] = np.select(conditions, choices, default="Potential High Value")
        return merged[cols].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 (3 = best) and assign one of 8 segments."""
        cols = list(rfm_df.columns) + ["R_score", "F_score", "M_score", "segment"] \
            if rfm_df is not None else ["store_id", "recency", "frequency", "monetary",
                                        "R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        out = rfm_df.copy()
        r_high, r_low = _resolve_cutoffs("recency", out["recency"], lower_is_better=True)
        f_high, f_low = _resolve_cutoffs("frequency", out["frequency"], lower_is_better=False)
        m_high, m_low = _resolve_cutoffs("monetary", out["monetary"], lower_is_better=False)

        out["R_score"] = _score(out["recency"], r_high, r_low, lower_is_better=True)
        out["F_score"] = _score(out["frequency"], f_high, f_low, lower_is_better=False)
        out["M_score"] = _score(out["monetary"], m_high, m_low, lower_is_better=False)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (r == 3, f == 3, m == 3)
            segments.append(SEGMENT_NAMES[key])
        out["segment"] = segments
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    def segment_statistics(self, df):
        """Store count proportion and amount contribution proportion per segment."""
        return compute_segment_statistics(df)

    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per integrated transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        analysis_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(analysis_input)
        decomp = self.time_series_decomposition(analysis_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(rfm, on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags[["store_id", "value_tag"]], on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_BASE_URL
            + "/"
            + result["store_id"].astype(str)
            + "/detail/"
            + date_str
        )

        result = result.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return result[PROCESSED_COLUMNS]
