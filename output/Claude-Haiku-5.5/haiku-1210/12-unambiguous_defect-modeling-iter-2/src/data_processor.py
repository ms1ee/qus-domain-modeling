"""Data extraction, cleansing, feature engineering, RFM segmentation and
STL-based time-series decomposition for high-value store analytics."""

import math
from datetime import datetime

import numpy as np
import pandas as pd

import config


OUTPUT_COLUMNS = [
    "store_key",
    "store_id",
    "trans_date",
    "amount",
    "biz_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _next_odd(value: float) -> int:
    """Smallest odd integer that is >= value."""
    v = int(math.ceil(value))
    return v if v % 2 == 1 else v + 1


def _moving_average(x: np.ndarray, window: int) -> np.ndarray:
    """Centered moving average with edge padding; output length equals input length."""
    if window <= 1:
        return x.copy()
    left = window // 2
    right = window - 1 - left
    padded = np.pad(x, (left, right), mode="edge")
    return np.convolve(padded, np.ones(window) / window, mode="valid")


def _loess(y: np.ndarray, span: int) -> np.ndarray:
    """Local linear loess smoother with tricube weights on an equally spaced index."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n <= 2:
        return y.copy()
    q = int(min(max(span, 2), n))
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        dist = np.abs(x - i)
        h = np.partition(dist, q - 1)[q - 1]
        if h <= 0:
            h = 1.0
        w = np.where(dist < h, (1.0 - (dist / h) ** 3) ** 3, 0.0)
        total = w.sum()
        if total <= 0:
            out[i] = y[i]
            continue
        xm = (w * x).sum() / total
        ym = (w * y).sum() / total
        sxx = (w * (x - xm) ** 2).sum()
        if sxx <= 1e-12:
            out[i] = ym
        else:
            slope = (w * (x - xm) * (y - ym)).sum() / sxx
            out[i] = ym + slope * (i - xm)
    return out


def _stl(values: np.ndarray, period: int):
    """Simplified STL (Cleveland et al.) decomposition.

    Returns (trend, seasonal) arrays. Residual = values - trend - seasonal.
    """
    n = len(values)
    span = config.STL_SEASONAL_SPAN
    trend_span = _next_odd(1.5 * period / (1.0 - 1.5 / span))
    trend = np.zeros(n, dtype=float)
    seasonal = np.zeros(n, dtype=float)

    for _ in range(config.STL_INNER_ITERATIONS):
        detrended = values - trend
        cycle = np.empty(n, dtype=float)
        # Step 1: smooth each cycle-subseries.
        for k in range(period):
            idx = np.arange(k, n, period)
            if len(idx) == 0:
                continue
            cycle[idx] = _loess(detrended[idx], span)
        # Step 2: low-pass filter of the smoothed cycle-subseries.
        low = _moving_average(cycle, period)
        low = _moving_average(low, period)
        low = _moving_average(low, 3)
        low = _loess(low, trend_span)
        # Step 3: deseasonalise and smooth the trend.
        seasonal = cycle - low
        trend = _loess(values - seasonal, trend_span)

    return trend, seasonal


class DataProcessor:
    """Processes the simulated tables into analysis-ready results."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables."""
        required = {
            "store": (store_df, ["store_key", "store_id", "brand_name", "org_path",
                                 "private_domain_type", "opening_date", "a_value_type"]),
            "sales": (sales_df, ["store_key", "store_id", "trans_date", "amount", "biz_id"]),
            "warehouse": (warehouse_df, ["biz_id", "git_repo"]),
        }
        for name, (df, cols) in required.items():
            if df is None:
                raise ValueError(f"{name} table is None")
            missing = [c for c in cols if c not in df.columns]
            if missing:
                raise ValueError(f"{name} table is missing columns: {missing}")

        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("Data has not been loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    # Cleansing helpers
    # ------------------------------------------------------------------
    def _clean_stores(self) -> pd.DataFrame:
        store = self._store_df.copy()
        brand = store["brand_name"]
        empty = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.where(~empty, config.DEFAULT_BRAND_NAME)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[store["a_value_type"] == config.HIGH_VALUE_TYPE]
        store = store[store["private_domain_type"].isin(config.RELEVANT_PRIVATE_DOMAIN_TYPES)]
        store = store.dropna(subset=["store_key", "opening_date"])
        store = store.drop_duplicates(subset=["store_key"], keep="first")
        return store

    def _clean_sales(self) -> pd.DataFrame:
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        # Remove records with NULL amount (and unusable keys/dates).
        sales = sales.dropna(subset=["amount", "trans_date", "store_key", "store_id", "biz_id"])
        return sales

    # ------------------------------------------------------------------
    # Integration
    # ------------------------------------------------------------------
    def data_integration(self) -> pd.DataFrame:
        """Clean, join and filter the loaded tables.

        Steps:
          1. Fill missing brand names, keep only high-value stores with relevant
             private domain types.
          2. Remove NULL amounts; remove abnormal rows (amount <= 0 or
             trans_date earlier than opening_date).
          3. Join sales to stores on store_key and sales to warehouses on biz_id.
          4. Deduplicate on (biz_id, trans_date, store_id), keeping the record
             that comes first when sorted by trans_date descending.
        """
        self._require_loaded()

        stores = self._clean_stores()
        sales = self._clean_sales()

        store_cols = [
            "store_key",
            "brand_name",
            "org_path",
            "private_domain_type",
            "opening_date",
            "a_value_type",
        ]
        joined = sales.merge(stores[store_cols], on="store_key", how="inner")

        # Outlier filtering.
        joined = joined[
            (joined["amount"] > 0) & (joined["trans_date"] >= joined["opening_date"])
        ]

        # Deduplication: sort by trans_date descending and keep the first row.
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=config.DEDUP_KEY, keep="first")

        warehouse = self._warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        joined = joined.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        return joined

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute per-store RFM metrics.

        recency   : days from the last transaction to now (datetime.now()).
        frequency : average monthly number of transactions.
        monetary  : average monthly transaction amount.
        Month count per store: (last - first trans_date).days / 30, at least 1.
        """
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        grouped = data.groupby("store_id")
        first = grouped["trans_date"].min()
        last = grouped["trans_date"].max()
        count = grouped.size().astype(float)
        total = grouped["amount"].sum()

        months = ((last - first).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        recency = (now - last).dt.days.clip(lower=0).astype(int)

        result = pd.DataFrame(
            {
                "recency": recency,
                "frequency": count / months,
                "monetary": total / months,
            }
        )
        result.index.name = "store_id"
        return result.reset_index()[columns]

    # ------------------------------------------------------------------
    # STL time-series decomposition
    # ------------------------------------------------------------------
    def _decompose_values(self, values: np.ndarray):
        """Decompose a monthly series; returns (trend, seasonal, residual) arrays."""
        n = len(values)
        if n < 4:
            return values.copy(), np.zeros(n), np.zeros(n)
        period = min(config.STL_SEASONAL_PERIOD, n // 2)
        period = max(period, 2)
        trend, seasonal = _stl(values, period)
        residual = values - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """STL decomposition of each store's monthly transaction amount.

        The monthly series is the sum of amounts per calendar month (missing
        months are zero-filled). The returned values are the latest components
        of each store's series.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["month"] = data["trans_date"].dt.to_period("M")
        monthly = data.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level="store_id"):
            s = pd.Series(
                series.values,
                index=series.index.get_level_values("month"),
            )
            full = pd.period_range(s.index.min(), s.index.max(), freq="M")
            values = s.reindex(full, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._decompose_values(values)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """Generate value_tag per store from RFM metrics and the STL trend.

        ratio = latest STL trend / average monthly transaction amount
          ratio >= TREND_GROWTH_RATIO -> "Growth High Value"
          ratio >= TREND_STABLE_RATIO -> "Stable High Value"
          otherwise                   -> "Potential High Value"
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "monetary"]].reset_index(drop=True).copy()
        base["monetary"] = base["monetary"].astype(float)
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan

        trend = base["trend"].astype(float).fillna(base["monetary"]).to_numpy()
        monetary = base["monetary"].to_numpy()
        denom = np.where(monetary > 0, monetary, np.nan)
        ratio = np.nan_to_num(trend / denom, nan=1.0)

        tags = np.select(
            [ratio >= config.TREND_GROWTH_RATIO, ratio >= config.TREND_STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Score each RFM dimension 1-3 (3 = best tier) and assign a segment."""
        columns = [
            "store_id",
            "recency",
            "frequency",
            "monetary",
            "R_score",
            "F_score",
            "M_score",
            "segment",
        ]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        result = rfm_df[["store_id", "recency", "frequency", "monetary"]].copy().reset_index(drop=True)
        rec = result["recency"].astype(float).to_numpy()
        freq = result["frequency"].astype(float).to_numpy()
        mon = result["monetary"].astype(float).to_numpy()

        r_t = config.RFM_RECENCY_THRESHOLDS
        f_t = config.RFM_FREQUENCY_THRESHOLDS
        m_t = config.RFM_MONETARY_THRESHOLDS

        # Recency: smaller is better.
        r_score = np.select([rec <= r_t["high"], rec <= r_t["medium"]], [3, 2], default=1)
        f_score = np.select([freq >= f_t["high"], freq >= f_t["medium"]], [3, 2], default=1)
        m_score = np.select([mon >= m_t["high"], mon >= m_t["medium"]], [3, 2], default=1)

        result["R_score"] = r_score.astype(int)
        result["F_score"] = f_score.astype(int)
        result["M_score"] = m_score.astype(int)
        result["segment"] = [
            config.SEGMENT_NAMES[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return result[columns]

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self) -> pd.DataFrame:
        """Run the whole pipeline; returns one row per transaction."""
        self._require_loaded()
        joined = self.data_integration()
        if joined.empty:
            return pd.DataFrame(columns=OUTPUT_COLUMNS)

        rfm_input = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = ["store_id", "recency", "frequency", "monetary", "segment"]
        result = joined.merge(seg[seg_cols], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            config.DETAIL_LINK_SCHEME
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/"
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result[OUTPUT_COLUMNS].reset_index(drop=True)
