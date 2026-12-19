"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


# Conditional filter on private domain type. None means every private domain type is kept.
# Set a list to restrict the join to those relevant types.
RELEVANT_PRIVATE_DOMAIN_TYPES = None
# Whether to additionally restrict stores to a_value_type == HIGH_VALUE_TYPE during the join.
APPLY_HIGH_VALUE_TYPE_FILTER = False
HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
MISSING_WAREHOUSE = "UNKNOWN_WAREHOUSE"
STL_PERIOD = 12

# Optional fixed industry thresholds. When None, tiers are derived from the
# data as tertiles across stores (the best third scores 3).
# recency: days since last transaction (lower is better)
# frequency: average monthly transaction count (higher is better)
# monetary: average monthly transaction amount (higher is better)
RFM_THRESHOLDS = None

# Keys: (R is high, F is high, M is high)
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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]


def _next_odd(value):
    value = int(np.ceil(value))
    return value if value % 2 == 1 else value + 1


def _loess(y, window):
    """Local linear LOESS smoothing with tricube weights over the nearest `window` points."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n <= 2:
        return y.copy()
    w = int(min(max(window, 2), n))
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        d = np.abs(x - i)
        idx = np.argsort(d, kind="stable")[:w]
        dist = d[idx]
        h = dist.max()
        if h == 0:
            wts = np.ones(len(idx))
        else:
            wts = (1.0 - (dist / h) ** 3) ** 3
        wts = np.clip(wts, 0.0, None)
        if np.count_nonzero(wts) < 2:
            if wts.sum() > 0:
                out[i] = np.average(y[idx], weights=wts)
            else:
                out[i] = y[idx].mean()
            continue
        X = np.column_stack([np.ones(len(idx)), x[idx] - i])
        sw = np.sqrt(wts)
        beta, *_ = np.linalg.lstsq(X * sw[:, None], y[idx] * sw, rcond=None)
        out[i] = beta[0]
    return out


def _stl(y, period, seasonal_window=7, inner_iter=2):
    """Simplified STL decomposition (LOESS-based) returning trend, seasonal, residual arrays."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    trend_window = _next_odd(1.5 * period / (1.0 - 1.5 / seasonal_window))
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner_iter):
        detrended = y - trend
        cycle = np.empty(n, dtype=float)
        for k in range(period):
            idx = np.arange(k, n, period)
            if len(idx) == 0:
                continue
            cycle[idx] = _loess(detrended[idx], seasonal_window)
        low = pd.Series(cycle).rolling(period, center=True, min_periods=1).mean()
        low = low.rolling(period, center=True, min_periods=1).mean()
        low = low.rolling(3, center=True, min_periods=1).mean().to_numpy()
        seasonal = cycle - low
        trend = _loess(y - seasonal, trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full processing pipeline on the loaded simulated tables."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Extraction, integration, cleansing, deduplication
    # ------------------------------------------------------------------ #
    def data_integration(self):
        self._check_loaded()

        # Store dimension: fill missing brand, apply conditional filters.
        stores = self.store_df.copy()
        if "brand_name" not in stores.columns:
            stores["brand_name"] = DEFAULT_BRAND
        stores["brand_name"] = (
            stores["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND)
        )
        mask = pd.Series(True, index=stores.index)
        if APPLY_HIGH_VALUE_TYPE_FILTER and "a_value_type" in stores.columns:
            mask &= stores["a_value_type"] == HIGH_VALUE_TYPE
        if RELEVANT_PRIVATE_DOMAIN_TYPES is not None:
            mask &= stores["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES)
        stores = stores[mask].copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        # One dimension row per store_key so the join does not fan out sales rows.
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: missing value handling.
        sales = self.sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Join store dimension and sales detail on store_key.
        merged = sales.merge(stores, on="store_key", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening date.
        merged = merged[
            (merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])
        ]

        # Deduplication on biz_id + trans_date + store_id, keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Join warehouse information on biz_id (left join keeps every sales row).
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(MISSING_WAREHOUSE)

        return merged.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date"])

        now = pd.Timestamp(datetime.now())
        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            months = max((last - first).days / 30.0, 1.0)
            recency = int((now - last).days)
            frequency = len(group) / months
            monetary = group["amount"].sum() / months
            rows.append((store_id, recency, float(frequency), float(monetary)))
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    # ------------------------------------------------------------------ #
    # STL time-series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            series = group.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").mean()
            full_index = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            monthly = monthly.reindex(full_index).interpolate(limit_direction="both")
            y = monthly.to_numpy(dtype=float)

            if len(y) >= 2 * STL_PERIOD:
                tr, se, re_ = _stl(y, STL_PERIOD)
                t, s_, r = float(tr[-1]), float(se[-1]), float(re_[-1])
            elif len(y) >= 2:
                x = np.arange(len(y), dtype=float)
                slope, intercept = np.polyfit(x, y, 1)
                t = float(intercept + slope * x[-1])
                s_ = 0.0
                r = float(y[-1] - t)
            else:
                t, s_, r = float(y[-1]), 0.0, 0.0
            rows.append((store_id, t, s_, r))
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or decomp_df is None or rfm_df.empty or decomp_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        merged = rfm_df[["store_id", "frequency"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        trend_median = merged["trend"].median()
        freq_median = merged["frequency"].median()
        growth = merged["trend"] > trend_median
        stable = merged["frequency"] >= freq_median
        merged["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[["store_id", "value_tag"]].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def _score_dimensions(self, recency, frequency, monetary):
        """Return 1-3 scores (3 = best tier) for R, F, M."""
        if RFM_THRESHOLDS is not None:
            t = RFM_THRESHOLDS
            r_score = np.where(recency <= t["recency"]["high"], 3,
                               np.where(recency <= t["recency"]["mid"], 2, 1))
            f_score = np.where(frequency >= t["frequency"]["high"], 3,
                               np.where(frequency >= t["frequency"]["mid"], 2, 1))
            m_score = np.where(monetary >= t["monetary"]["high"], 3,
                               np.where(monetary >= t["monetary"]["mid"], 2, 1))
            return r_score, f_score, m_score

        # Data-driven tertiles: the best third of stores scores 3, middle third 2, rest 1.
        r_lo, r_hi = np.quantile(recency, [1 / 3, 2 / 3])
        f_lo, f_hi = np.quantile(frequency, [1 / 3, 2 / 3])
        m_lo, m_hi = np.quantile(monetary, [1 / 3, 2 / 3])
        r_score = np.where(recency <= r_lo, 3, np.where(recency <= r_hi, 2, 1))
        f_score = np.where(frequency >= f_hi, 3, np.where(frequency >= f_lo, 2, 1))
        m_score = np.where(monetary >= m_hi, 3, np.where(monetary >= m_lo, 2, 1))
        return r_score, f_score, m_score

    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        recency = out["recency"].astype(float).to_numpy()
        frequency = out["frequency"].astype(float).to_numpy()
        monetary = out["monetary"].astype(float).to_numpy()

        r_score, f_score, m_score = self._score_dimensions(recency, frequency, monetary)

        out["R_score"] = np.asarray(r_score).astype(int)
        out["F_score"] = np.asarray(f_score).astype(int)
        out["M_score"] = np.asarray(m_score).astype(int)
        out["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        df = self.data_integration()
        extra_cols = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]

        if df.empty:
            result = df.copy()
            for col in extra_cols:
                result[col] = pd.Series(dtype=object)
            return result

        metrics_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[RFM_COLUMNS + ["segment"]]

        result = df.merge(seg, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        # Repository URI referring to the warehouse (git_repo), the store, and the transaction date.
        result["detail_link"] = (
            "https://" + result["git_repo"].astype(str)
            + "/" + result["store_id"].astype(str)
            + "/" + date_str
        )
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        return result.reset_index(drop=True)
