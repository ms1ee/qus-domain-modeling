"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""
from datetime import datetime

import numpy as np
import pandas as pd

DEFAULT_BRAND_NAME = "Unknown Brand"
DETAIL_LINK_SCHEME = "repo://"
HIGH_VALUE_TYPE = "High Value"

# Maps (R is high, F is high, M is high) to the segment name.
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

RFM_OUTPUT_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]


def _odd(value):
    value = int(round(value))
    return value if value % 2 == 1 else value + 1


def _centered_moving_average(values, window):
    """Moving average with output length equal to input length (edge padded)."""
    window = max(1, int(window))
    if window == 1:
        return np.asarray(values, dtype=float).copy()
    pad_left = window // 2
    pad_right = window - 1 - pad_left
    padded = np.pad(np.asarray(values, dtype=float), (pad_left, pad_right), mode="edge")
    kernel = np.ones(window) / window
    return np.convolve(padded, kernel, mode="valid")


def _loess_1d(x, y, span):
    """Tricube-weighted local linear regression smoother."""
    n = len(y)
    span = max(2, min(int(span), n))
    out = np.empty(n, dtype=float)
    for i in range(n):
        dist = np.abs(x - x[i])
        bandwidth = np.partition(dist, span - 1)[span - 1]
        if bandwidth <= 0:
            weights = np.ones(n)
        else:
            u = dist / (bandwidth * 1.000001)
            weights = np.clip(1.0 - u ** 3, 0.0, None) ** 3
        sw = np.sqrt(weights)
        design = np.column_stack([np.ones(n), x - x[i]]) * sw[:, None]
        target = y * sw
        beta = np.linalg.lstsq(design, target, rcond=None)[0]
        out[i] = beta[0]
    return out


def _stl_components(y, period=12):
    """Simplified STL decomposition (loess-based) returning trend, seasonal, residual arrays."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 2 * period:
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
        return trend, seasonal, y - trend - seasonal

    seasonal_span = 7
    trend_span = _odd(np.ceil(1.5 * period / (1 - 1.5 / period)))
    x = np.arange(n, dtype=float)
    trend = np.zeros(n)
    seasonal = np.zeros(n)

    for _ in range(2):  # inner loop iterations
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            if len(idx) == 0:
                continue
            cycle[idx] = _loess_1d(np.arange(len(idx), dtype=float), detrended[idx], seasonal_span)
        low = _centered_moving_average(cycle, period)
        low = _centered_moving_average(low, period)
        low = _centered_moving_average(low, 3)
        low = _loess_1d(x, low, trend_span)
        seasonal = cycle - low
        trend = _loess_1d(x, y - seasonal, trend_span)

    residual = y - trend - seasonal
    return trend, seasonal, residual


def _normalize_key(value):
    """Canonical string form of a join key so that 1, 1.0 and '1' match."""
    if value is None:
        return None
    if isinstance(value, (float, np.floating)):
        if np.isnan(value):
            return None
        if float(value).is_integer():
            return str(int(value))
        return str(value).strip()
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    text = str(value).strip()
    if text == "" or text.lower() in ("nan", "none", "nat"):
        return None
    return text


class DataProcessor:
    """Runs the full store-analytics pipeline on loaded tables."""

    # Configurable industry thresholds (RFM scoring: score 3 = best tier)
    RECENCY_THRESHOLDS = {"high": 30, "mid": 180}        # days; lower is better
    FREQUENCY_THRESHOLDS = {"high": 1.0, "mid": 0.5}     # avg monthly transactions
    MONETARY_THRESHOLDS = {"high": 1500.0, "mid": 500.0} # avg monthly amount
    STL_PERIOD = 12
    GROWTH_RATIO = 0.05

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

        self.store_df["store_id"] = self.store_df["store_id"].astype(str).str.strip()
        self.sales_df["biz_id"] = self.sales_df["biz_id"].astype(str).str.strip()
        self.warehouse_df["biz_id"] = self.warehouse_df["biz_id"].astype(str).str.strip()

        self.store_df["opening_date"] = pd.to_datetime(self.store_df["opening_date"], errors="coerce")
        self.sales_df["trans_date"] = pd.to_datetime(self.sales_df["trans_date"], errors="coerce")
        self.sales_df["amount"] = pd.to_numeric(self.sales_df["amount"], errors="coerce")

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration
    def data_integration(self):
        """Join store, sales and warehouse tables and keep only High Value stores."""
        self._check_loaded()
        stores = self.store_df.copy()
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        high_value = stores[stores["a_value_type"] == HIGH_VALUE_TYPE].copy()

        # Join on a normalised key; the output keeps the store-side store_key values.
        high_value["_join_key"] = high_value["store_key"].map(_normalize_key)
        high_value = high_value[high_value["_join_key"].notna()]

        sales = self.sales_df.copy()
        sales["_join_key"] = sales["store_key"].map(_normalize_key)
        sales = sales[sales["_join_key"].notna()].drop(columns=["store_key"])

        merged = high_value.merge(sales, on="_join_key", how="inner")
        merged = merged.drop(columns=["_join_key"])
        merged = merged.merge(self.warehouse_df, on="biz_id", how="inner")
        return merged.reset_index(drop=True)

    # ------------------------------------------------------- cleansing
    def _cleanse(self, df):
        if df.empty:
            return df.reset_index(drop=True)
        df = df.copy()

        # Missing values
        brand = df["brand_name"]
        valid_brand = brand.notna() & (brand.astype(str).str.strip() != "")
        df["brand_name"] = brand.where(valid_brand, DEFAULT_BRAND_NAME)
        df = df[df["amount"].notna()]

        # Outliers
        df = df[df["amount"] > 0]
        df = df[df["trans_date"].notna() & df["opening_date"].notna()]
        df = df[df["trans_date"] >= df["opening_date"]]

        # Deduplication on (biz_id, trans_date, store_id), keep latest by trans_date desc
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        return df.sort_values(["store_id", "trans_date"]).reset_index(drop=True)

    # ------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_OUTPUT_COLUMNS)
        now = datetime.now()
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            months = max((last - first).days / 30.0, 1.0)
            recency = int((now - last).days)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append({
                "store_id": store_id,
                "recency": recency,
                "frequency": float(frequency),
                "monetary": float(monetary),
            })
        return pd.DataFrame(rows, columns=RFM_OUTPUT_COLUMNS)

    # ------------------------------------------------- time series STL
    def time_series_decomposition(self, df):
        """One row per store: latest trend, seasonal and residual components."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        rows = []
        for store_id, group in data.groupby("store_id"):
            series = group.set_index("trans_date")["amount"].astype(float).sort_index()
            monthly = series.resample("MS").mean()
            monthly = monthly.interpolate(method="linear", limit_direction="both")
            y = monthly.to_numpy(dtype=float)
            y = y[~np.isnan(y)]
            if len(y) == 0:
                trend_v = seasonal_v = residual_v = 0.0
            else:
                trend, seasonal, residual = _stl_components(y, period=self.STL_PERIOD)
                trend_v = float(trend[-1])
                seasonal_v = float(seasonal[-1])
                residual_v = float(residual[-1])
            rows.append({
                "store_id": store_id,
                "trend": trend_v,
                "seasonal": seasonal_v,
                "residual": residual_v,
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from RFM and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)
        decomp_part = decomp_df[["store_id", "trend"]] if decomp_df is not None and not decomp_df.empty \
            else pd.DataFrame(columns=["store_id", "trend"])
        merged = rfm_df[["store_id", "frequency", "monetary"]].merge(decomp_part, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(0.0).astype(float)
        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        frequency = merged["frequency"].to_numpy(dtype=float)

        ratio = np.zeros(len(merged))
        mask = monetary > 0
        ratio[mask] = trend[mask] / monetary[mask]

        conditions = [
            ratio > self.GROWTH_RATIO,
            (ratio < -self.GROWTH_RATIO) | (frequency < self.FREQUENCY_THRESHOLDS["high"]),
        ]
        choices = ["Growth High Value", "Potential High Value"]
        tags = np.select(conditions, choices, default="Stable High Value")
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------- RFM segmentation
    @staticmethod
    def _score(values, thresholds, higher_is_better):
        values = np.asarray(values, dtype=float)
        high = thresholds["high"]
        mid = thresholds["mid"]
        if higher_is_better:
            score = np.where(values >= high, 3, np.where(values >= mid, 2, 1))
        else:
            score = np.where(values <= high, 3, np.where(values <= mid, 2, 1))
        return score.astype(int)

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3, 3 = best) and segment columns."""
        out = rfm_df.copy()
        out["R_score"] = self._score(out["recency"], self.RECENCY_THRESHOLDS, higher_is_better=False)
        out["F_score"] = self._score(out["frequency"], self.FREQUENCY_THRESHOLDS, higher_is_better=True)
        out["M_score"] = self._score(out["monetary"], self.MONETARY_THRESHOLDS, higher_is_better=True)
        segments = []
        for r, f, m in zip(out["R_score"].tolist(), out["F_score"].tolist(), out["M_score"].tolist()):
            key = (r == 3, f == 3, m == 3)
            segments.append(SEGMENT_MAP[key])
        out["segment"] = pd.Series(segments, index=out.index, dtype=object)
        return out

    # ------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        joined = self.data_integration()
        cleaned = self._cleanse(joined)

        rfm_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        result = cleaned.merge(
            segmented[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id", how="left",
        )
        result = result.merge(tags[TAG_COLUMNS], on="store_id", how="left")

        trans_dates = pd.to_datetime(result["trans_date"])
        date_str = trans_dates.dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_SCHEME
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + date_str
        )
        result["trans_date"] = trans_dates
        self.processed_df = result.reset_index(drop=True)
        return self.processed_df
