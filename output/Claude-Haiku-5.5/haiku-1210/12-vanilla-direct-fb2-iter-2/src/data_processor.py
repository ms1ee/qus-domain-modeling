"""Data integration, cleansing, feature engineering, RFM segmentation and STL decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPE = "High Value"
PRIVATE_DOMAIN_FILTER = ["Headquarters Direct", "Regional Focus"]
UNKNOWN_BRAND = "Unknown Brand"

# (R_score, F_score, M_score) -> segment name; score 3 counts as "high".
SEGMENT_NAMES = {
    (3, 3, 3): "High-Value Customer",
    (1, 3, 3): "Important Retention Customer",
    (3, 1, 3): "Important Development Customer",
    (1, 1, 3): "Important Recovery Customer",
    (3, 3, 1): "General Value Customer",
    (1, 3, 1): "General Retained Customer",
    (3, 1, 1): "General Development Customer",
    (1, 1, 1): "General New Customer",
}

DETAIL_COLUMNS = ["store_id", "recency", "frequency", "monetary"]


def _loess_fit(values, half_width):
    """Local weighted linear smoother (tricube weights) over an index window."""
    values = np.asarray(values, dtype=float)
    n = len(values)
    if n == 0:
        return np.array([], dtype=float)
    if n == 1 or half_width <= 0:
        return values.copy()

    h = float(half_width)
    fitted = np.empty(n, dtype=float)
    x = np.arange(n, dtype=float)
    for i in range(n):
        lo = max(0, i - half_width)
        hi = min(n, i + half_width + 1)
        xs = x[lo:hi]
        ys = values[lo:hi]
        d = np.abs(xs - i) / (h + 1.0)
        w = np.clip((1.0 - d ** 3) ** 3, 0.0, None)
        sw = w.sum()
        if sw <= 0:
            fitted[i] = values[i]
            continue
        swx = (w * xs).sum()
        swy = (w * ys).sum()
        swxx = (w * xs * xs).sum()
        swxy = (w * xs * ys).sum()
        denom = sw * swxx - swx * swx
        if abs(denom) < 1e-12:
            fitted[i] = swy / sw
        else:
            b = (sw * swxy - swx * swy) / denom
            a = (swy - b * swx) / sw
            fitted[i] = a + b * i
    return fitted


def _stl_decompose(y, period):
    """Simplified STL decomposition returning (trend, seasonal, residual)."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.array([], dtype=float)
        return empty, empty.copy(), empty.copy()
    if n < 2:
        return y.copy(), np.zeros(n), np.zeros(n)

    seasonal_on = period > 1 and n >= 2 * period
    if seasonal_on:
        trend_hw = period + period // 2
        iterations = 2
    else:
        trend_hw = max(1, min(6, n // 4))
        iterations = 1

    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(iterations):
        trend = _loess_fit(y - seasonal, trend_hw)
        if seasonal_on:
            detrended = y - trend
            new_seasonal = np.zeros(n)
            for k in range(period):
                idx = np.arange(k, n, period)
                new_seasonal[idx] = _loess_fit(detrended[idx], 1)
            pos_mean = np.array(
                [new_seasonal[k::period].mean() for k in range(period)]
            )
            seasonal = new_seasonal - pos_mean[np.arange(n) % period]

    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the analytics pipeline over loaded store, sales and warehouse tables."""

    # Configurable industry thresholds: (high_limit, medium_limit)
    RFM_THRESHOLDS = {
        "recency": (90.0, 180.0),      # days; high if <= high_limit, medium if <= medium_limit
        "frequency": (1.0, 0.5),       # monthly transactions; high if >= high_limit
        "monetary": (1000.0, 500.0),   # monthly amount; high if >= high_limit
    }
    STL_PERIOD = 12
    GROWTH_RATIO = 1.05

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # --------------------------------------------------------------- loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data not loaded. Call load_data() first.")

    # ------------------------------------------------------------ integration
    def data_integration(self):
        """Join store, sales and warehouse tables and apply the store filters."""
        self._require_loaded()

        store = self.store_df.copy()
        brand = store["brand_name"]
        valid_brand = brand.notna() & (brand.astype(str).str.strip() != "")
        store["brand_name"] = brand.where(valid_brand, UNKNOWN_BRAND)
        store = store[
            (store["a_value_type"] == HIGH_VALUE_TYPE)
            & (store["private_domain_type"].isin(PRIVATE_DOMAIN_FILTER))
        ]

        sales = self.sales_df.copy()
        merged = sales.merge(store, on="store_key", how="inner")
        merged = merged.merge(self.warehouse_df, on="biz_id", how="inner")
        return merged.reset_index(drop=True)

    # -------------------------------------------------------------- cleansing
    def _cleanse(self, df):
        if df.empty:
            return df.copy()
        out = df.copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"])
        out["opening_date"] = pd.to_datetime(out["opening_date"], errors="coerce")
        out["amount"] = pd.to_numeric(out["amount"], errors="coerce")

        out = out[out["amount"].notna()]
        out = out[out["amount"] > 0]
        out = out[out["trans_date"] >= out["opening_date"]]

        # Keep the latest record (first row after sorting by trans_date descending).
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        out = out.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return out

    # ------------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=DETAIL_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount"])
        if data.empty:
            return pd.DataFrame(columns=DETAIL_COLUMNS)

        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = np.maximum(span_days.to_numpy(dtype=float) / 30.0, 1.0)

        now = pd.Timestamp(datetime.now())
        recency = (now - grouped["last_date"]).dt.days.astype(float)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency.to_numpy(),
                "frequency": grouped["txn_count"].to_numpy(dtype=float) / months,
                "monetary": grouped["total_amount"].to_numpy(dtype=float) / months,
            }
        )
        return result[DETAIL_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------- decomposition
    def time_series_decomposition(self, df):
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)
        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum().sort_index()
            full_idx = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            series = monthly.reindex(full_idx, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(series, self.STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "frequency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        base["trend"] = base["trend"].fillna(0.0)

        monetary = base["monetary"].where(base["monetary"] > 0)
        ratio = (base["trend"] / monetary).fillna(0.0)
        median_freq = base["frequency"].median()

        base["value_tag"] = np.select(
            [ratio >= self.GROWTH_RATIO, base["frequency"] < median_freq],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return base[columns].reset_index(drop=True)

    # ------------------------------------------------------- RFM segmentation
    @staticmethod
    def _tier_scores(values, high_test, medium_test):
        """Score a dimension 1-3 with fixed thresholds.

        If the fixed thresholds leave every store in one tier (no variation),
        fall back to a rank-based split into thirds so that the dimension
        can still discriminate between stores.
        """
        scores = np.select([high_test, medium_test], [3, 2], default=1).astype(int)
        if len(scores) > 1 and np.unique(scores).size == 1:
            pct = pd.Series(values, dtype=float).rank(method="average", pct=True).to_numpy()
            scores = np.select([pct > 2.0 / 3.0, pct > 1.0 / 3.0], [3, 2], default=1).astype(int)
        return scores

    def rfm_segmentation(self, rfm_df):
        df = rfm_df.copy()
        if df.empty:
            for col in ["R_score", "F_score", "M_score"]:
                df[col] = pd.Series(dtype=int)
            df["segment"] = pd.Series(dtype=object)
            return df

        r_hi, r_mid = self.RFM_THRESHOLDS["recency"]
        f_hi, f_mid = self.RFM_THRESHOLDS["frequency"]
        m_hi, m_mid = self.RFM_THRESHOLDS["monetary"]

        rec = df["recency"].astype(float).to_numpy()
        freq = df["frequency"].astype(float).to_numpy()
        mon = df["monetary"].astype(float).to_numpy()

        # Recency: smaller is better, so the score is inverted relative to value.
        df["R_score"] = self._tier_scores(-rec, rec <= r_hi, rec <= r_mid)
        df["F_score"] = self._tier_scores(freq, freq >= f_hi, freq >= f_mid)
        df["M_score"] = self._tier_scores(mon, mon >= m_hi, mon >= m_mid)

        segments = []
        for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"]):
            key = (
                3 if r == 3 else 1,
                3 if f == 3 else 1,
                3 if m == 3 else 1,
            )
            segments.append(SEGMENT_NAMES[key])
        df["segment"] = segments
        return df.reset_index(drop=True)

    # ------------------------------------------------------------ pipeline
    def process_all(self):
        self._require_loaded()
        joined = self._cleanse(self.data_integration())

        result_columns = [
            "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
            "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
        ]
        if joined.empty:
            return pd.DataFrame(columns=result_columns)

        rfm_input = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = joined.merge(seg[DETAIL_COLUMNS], on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + date_str
        )

        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result[result_columns]
