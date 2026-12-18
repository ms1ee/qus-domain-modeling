"""Data loading, cleansing, feature engineering, RFM segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd

SEGMENT_MAP = {
    # (R high, F high, M high) -> segment
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}

RESULT_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _select_period(n):
    """Choose a seasonal period supported by the series length (0 = none)."""
    for period in (12, 6, 3):
        if n >= 2 * period:
            return period
    return 0


def _stl_decompose(values, period):
    """Simplified STL-style decomposition using numpy only.

    Trend: centered moving average over one seasonal cycle.
    Seasonal: mean detrended value per cycle position, centered.
    Residual: observed - trend - seasonal.
    Falls back to a linear trend when the series is too short.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty, empty

    if period < 2 or n < 2 * period:
        x = np.arange(n, dtype=float)
        if n >= 2:
            slope, intercept = np.polyfit(x, y, 1)
            trend = slope * x + intercept
        else:
            trend = y.copy()
        seasonal = np.zeros(n)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    if period % 2 == 0:
        kernel = np.r_[0.5, np.ones(period - 1), 0.5] / period
    else:
        kernel = np.ones(period) / period
    trend = np.convolve(y, kernel, mode="same")
    half = len(kernel) // 2
    trend[:half] = trend[half]
    trend[n - half:] = trend[n - half - 1]

    detrended = y - trend
    seasonal_raw = np.array([detrended[i::period].mean() for i in range(period)])
    seasonal_raw = seasonal_raw - seasonal_raw.mean()
    seasonal = np.array([seasonal_raw[i % period] for i in range(n)])
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        # Configurable industry thresholds.
        # Recency is in days since last transaction (lower is better).
        # Frequency is average monthly transactions (higher is better).
        # Monetary is average monthly transaction amount (higher is better).
        self.rfm_thresholds = {
            "recency_high": 90,
            "recency_mid": 180,
            "frequency_high": 2.0,
            "frequency_mid": 1.0,
            "monetary_high": 10000.0,
            "monetary_mid": 5000.0,
        }
        self.growth_ratio = 1.1
        self.stable_ratio = 0.9
        self._integrated = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def data_integration(self):
        """Clean, join and filter the loaded tables; returns all joined columns."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded; call load_data() first.")

        # Store dimension: fill missing brand names, keep High Value stores only.
        store = self.store_df.copy()
        store["brand_name"] = store["brand_name"].replace("", np.nan).fillna("Unknown Brand")
        store = store[store["a_value_type"] == "High Value"].copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # Sales detail: drop NULL amounts, normalise types.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])

        # Join sales with stores via store_key.
        merged = sales.merge(store, on="store_key", how="inner")

        # Outlier filtering: amount <= 0 or transaction before store opening.
        mask = (
            (merged["amount"] > 0)
            & merged["trans_date"].notna()
            & merged["opening_date"].notna()
            & (merged["trans_date"] >= merged["opening_date"])
        )
        merged = merged[mask]

        # Join with warehouse information via biz_id.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest row.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return merged

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        now = datetime.now()
        rows = []
        for store_id, grp in data.groupby("store_id"):
            first = grp["trans_date"].min()
            last = grp["trans_date"].max()
            months = max((last - first).days / 30, 1.0)
            recency = max((now - last).days, 0)
            frequency = len(grp) / months
            monetary = grp["amount"].sum() / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": float(recency),
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    def time_series_decomposition(self, df):
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, grp in data.groupby("store_id"):
            months = grp["trans_date"].dt.to_period("M")
            monthly = grp.groupby(months)["amount"].sum()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index, fill_value=0.0).astype(float).to_numpy()
            period = _select_period(len(series))
            trend, seasonal, residual = _stl_decompose(series, period)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    def generate_value_tags(self, rfm_df, decomp_df):
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "recency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
            base = base.merge(trend_df, on="store_id", how="left")
        else:
            base["trend"] = np.nan
        base["trend"] = base["trend"].fillna(base["monetary"])

        recency = base["recency"].astype(float).to_numpy()
        monetary = base["monetary"].astype(float).to_numpy()
        trend = base["trend"].astype(float).to_numpy()
        ratio = np.where(monetary > 0, trend / np.where(monetary > 0, monetary, 1.0), 0.0)

        conditions = [
            recency > self.rfm_thresholds["recency_mid"],
            ratio >= self.growth_ratio,
            ratio >= self.stable_ratio,
        ]
        choices = ["Potential High Value", "Growth High Value", "Stable High Value"]
        tags = np.select(conditions, choices, default="Potential High Value")

        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags}, columns=cols)

    def rfm_segmentation(self, rfm_df):
        result = rfm_df.copy()
        t = self.rfm_thresholds

        recency = result["recency"].astype(float).to_numpy()
        frequency = result["frequency"].astype(float).to_numpy()
        monetary = result["monetary"].astype(float).to_numpy()

        r_score = np.select(
            [recency <= t["recency_high"], recency <= t["recency_mid"]], [3, 2], default=1
        ).astype(int)
        f_score = np.select(
            [frequency >= t["frequency_high"], frequency >= t["frequency_mid"]], [3, 2], default=1
        ).astype(int)
        m_score = np.select(
            [monetary >= t["monetary_high"], monetary >= t["monetary_mid"]], [3, 2], default=1
        ).astype(int)

        result["R_score"] = r_score
        result["F_score"] = f_score
        result["M_score"] = m_score

        segments = []
        for r, f, m in zip(r_score, f_score, m_score):
            key = (int(r == 3), int(f == 3), int(m == 3))
            segments.append(SEGMENT_MAP[key])
        result["segment"] = segments
        return result

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        integrated = self.data_integration()
        self._integrated = integrated

        if integrated.empty:
            result = integrated.copy()
            for col in RESULT_EXTRA_COLUMNS:
                result[col] = pd.Series(dtype=object)
            result["trans_date"] = pd.to_datetime(result["trans_date"])
            return result

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm_df = self.calculate_rfm_metrics(base)
        decomp_df = self.time_series_decomposition(base)
        seg_df = self.rfm_segmentation(rfm_df)
        tags_df = self.generate_value_tags(rfm_df, decomp_df)

        stats = seg_df[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = integrated.merge(stats, on="store_id", how="left")
        result = result.merge(tags_df, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            f"https://dataportal.local/store-detail?store_id={sid}&trans_date={d:%Y-%m-%d}"
            for sid, d in zip(result["store_id"], result["trans_date"])
        ]
        return result.reset_index(drop=True)
