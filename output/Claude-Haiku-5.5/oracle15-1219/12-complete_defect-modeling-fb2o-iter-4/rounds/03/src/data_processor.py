"""Data extraction integration, cleansing, RFM analytics, STL decomposition and value tagging."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
DETAIL_LINK_BASE = "https://dataportal.example.com/high-value-stores/detail"
STL_PERIOD = 12  # monthly data, yearly seasonality

# Configurable RFM thresholds (industry-style tier cut-offs).
# recency: days since last transaction, lower is better.
# frequency: average monthly transaction count.
# monetary: average monthly transaction amount.
RFM_THRESHOLDS = {
    "recency": {"high": 30, "medium": 90},
    "frequency": {"high": 4.0, "medium": 2.0},
    "monetary": {"high": 5000.0, "medium": 2000.0},
}

# Value tag cut-offs on trend / monetary ratio.
GROWTH_RATIO = 1.05
STABLE_RATIO = 0.95

# Key: (R is high, F is high, M is high)
SEGMENT_MAP = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}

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
    "R_score",
    "F_score",
    "M_score",
    "segment",
    "value_tag",
    "detail_link",
]


def _odd(n):
    n = int(n)
    return n if n % 2 == 1 else n + 1


def _loess_1d(y, window):
    """Local linear LOESS smoothing with tricube weights on an equally spaced series."""
    y = np.asarray(y, dtype=float)
    n = y.size
    if n <= 1:
        return y.copy()
    half = max(int(window) // 2, 1)
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        xs = x[lo:hi] - x[i]
        dist = np.abs(xs)
        bandwidth = dist.max() + 1.0
        w = (1.0 - (dist / bandwidth) ** 3) ** 3
        X = np.column_stack([np.ones_like(xs), xs])
        Xw = X * w[:, None]
        A = X.T @ Xw + 1e-8 * np.eye(2)
        b = Xw.T @ y[lo:hi]
        beta = np.linalg.solve(A, b)
        out[i] = beta[0]
    return out


def _stl_decompose(values, period=STL_PERIOD, inner_iterations=2):
    """Simplified STL decomposition (LOESS trend, cycle-subseries seasonal, residual)."""
    y = np.asarray(values, dtype=float)
    n = y.size
    if n == 0:
        return np.array([]), np.array([]), np.array([])
    if n < 2 * period:
        trend = _loess_1d(y, _odd(max(3, n // 2)))
        seasonal = np.zeros(n)
        residual = y - trend
        return trend, seasonal, residual

    trend_window = _odd(2 * period + 1)
    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(inner_iterations):
        trend = _loess_1d(y - seasonal, trend_window)
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            cycle[idx] = _loess_1d(detrended[idx], 3)
        low_pass = pd.Series(cycle).rolling(period, center=True, min_periods=1).mean().to_numpy()
        seasonal = cycle - low_pass
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Integrates, cleanses and analyzes high-value store sales data."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.thresholds = {k: dict(v) for k, v in RFM_THRESHOLDS.items()}

    def load_data(self, store_df, sales_df, warehouse_df):
        """Store copies of the three source tables."""
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def data_integration(self):
        """Join the loaded tables and keep only High Value stores, retaining all columns."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded; call load_data first")

        stores = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouse = self.warehouse_df.copy()

        # Conditional filtering: retain only stores with a_value_type='High Value'
        type_norm = stores["a_value_type"].astype(str).str.strip().str.lower()
        stores = stores[type_norm == HIGH_VALUE_TYPE.lower()]
        stores = stores.drop_duplicates(subset=["store_key"])
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])

        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        warehouse = warehouse.drop_duplicates(subset=["biz_id"])

        # Multi-table join: store_key (store <-> sales), biz_id (sales <-> warehouse)
        joined = sales.merge(stores, on="store_key", how="inner")
        joined = joined.merge(warehouse, on="biz_id", how="left")

        joined = joined.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return joined.reset_index(drop=True)

    def _cleanse(self, joined):
        """Missing value handling, outlier filtering and composite-key deduplication."""
        if joined.empty:
            return joined

        data = joined.copy()
        # Missing values: default brand name, drop NULL amounts
        data["brand_name"] = data["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND_NAME)
        data = data.dropna(subset=["amount", "trans_date"])

        # Outlier filtering: non-positive amounts or transactions before opening
        data = data[data["amount"] > 0]
        data = data[data["trans_date"] >= pd.to_datetime(data["opening_date"])]

        # Deduplication: keep the latest record per composite key
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return data.reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """Compute recency, monthly frequency and monthly monetary value per store."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        today = pd.Timestamp(datetime.now()).normalize()
        rows = []
        for store_id, group in data.groupby("store_id", sort=True):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            months = max((last - first).days / 30.0, 1.0)
            recency = max(int((today - last.normalize()).days), 0)
            frequency = float(len(group)) / months
            monetary = float(group["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": frequency,
                    "monetary": monetary,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def time_series_decomposition(self, df):
        """STL-decompose each store's monthly transaction amount; return latest components."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        rows = []
        for store_id, group in data.groupby("store_id", sort=True):
            periods = group["trans_date"].dt.to_period("M")
            monthly = group.groupby(periods)["amount"].sum()
            full = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full).fillna(0.0).astype(float).to_numpy()
            trend, seasonal, residual = _stl_decompose(series, period=STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Derive value_tag by comparing the STL trend level with the average monthly amount."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or decomp_df is None or len(rfm_df) == 0 or len(decomp_df) == 0:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=columns)

        monetary = merged["monetary"].astype(float).to_numpy()
        trend = merged["trend"].astype(float).to_numpy()
        safe_monetary = np.where(monetary > 0, monetary, 1.0)
        ratio = np.where(monetary > 0, trend / safe_monetary, 0.0)

        tags = np.select(
            [ratio >= GROWTH_RATIO, ratio >= STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers (1-3) and assign one of 8 segment types."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        t = self.thresholds
        recency = pd.to_numeric(out["recency"]).to_numpy(dtype=float)
        frequency = pd.to_numeric(out["frequency"]).to_numpy(dtype=float)
        monetary = pd.to_numeric(out["monetary"]).to_numpy(dtype=float)

        # Recency: fewer days since last transaction is better
        r_score = np.select(
            [recency <= t["recency"]["high"], recency <= t["recency"]["medium"]],
            [3, 2],
            default=1,
        )
        f_score = np.select(
            [frequency >= t["frequency"]["high"], frequency >= t["frequency"]["medium"]],
            [3, 2],
            default=1,
        )
        m_score = np.select(
            [monetary >= t["monetary"]["high"], monetary >= t["monetary"]["medium"]],
            [3, 2],
            default=1,
        )

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = [
            SEGMENT_MAP[(int(r == 3), int(f == 3), int(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out

    def process_all(self):
        """Run the full pipeline; return one row per transaction with analytics columns."""
        base = self._cleanse(self.data_integration())
        if base.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metrics_input = base[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_info = seg[
            ["store_id", "recency", "frequency", "monetary", "R_score", "F_score", "M_score", "segment"]
        ].merge(tags, on="store_id", how="left")

        result = base.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + "?store_key=" + result["store_key"].astype(str)
            + "&store_id=" + result["store_id"].astype(str)
            + "&biz_id=" + result["biz_id"].astype(str)
            + "&trans_date=" + date_str
        )

        result = result.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return result.reset_index(drop=True)
