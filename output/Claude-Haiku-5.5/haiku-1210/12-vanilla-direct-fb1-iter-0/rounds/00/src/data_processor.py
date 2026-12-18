"""Data integration, cleansing, feature engineering, RFM segmentation and STL-style decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
VALID_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
UNKNOWN_BRAND = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
STL_PERIOD = 12  # monthly data, yearly seasonality

# Mapping from (R_high, F_high, M_high) to segment name.
# A dimension counts as "high" only when its score is 3.
SEGMENT_BY_FLAGS = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}
SEGMENT_ORDER = list(SEGMENT_BY_FLAGS.values())

PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


def _stl_decompose(y, period=STL_PERIOD, iterations=3):
    """
    Simplified STL-style decomposition implemented with numpy/pandas
    (statsmodels is not available). Returns (trend, seasonal, residual) arrays.
    Falls back to a linear trend with zero seasonality when there is too little data.
    """
    y = np.asarray(y, dtype=float)
    n = y.size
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
    else:
        seasonal = np.zeros(n)
        trend = np.zeros(n)
        phase = np.arange(n) % period
        for _ in range(iterations):
            deseasoned = y - seasonal
            trend = (
                pd.Series(deseasoned)
                .rolling(window=period, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
            detrended = y - trend
            pattern = np.array([detrended[phase == p].mean() for p in range(period)])
            pattern = pattern - pattern.mean()
            seasonal = pattern[phase]
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Loads simulated tables, cleans and integrates them, and computes analytics features."""

    def __init__(
        self,
        recency_thresholds=(90, 180),
        frequency_thresholds=(2.0, 4.0),
        monetary_thresholds=None,
        monetary_quantiles=(0.33, 0.67),
        trend_band=0.05,
    ):
        """
        recency_thresholds: (best_max_days, mid_max_days); score 3 if recency <= best_max_days.
        frequency_thresholds: (mid_min, high_min) monthly transactions; score 3 if >= high_min.
        monetary_thresholds: optional fixed (mid_min, high_min); if None, data quantiles are used.
        monetary_quantiles: quantiles used for monetary tiers when monetary_thresholds is None.
        trend_band: relative band around the trend used to label Stable vs Growth.
        """
        self.recency_thresholds = recency_thresholds
        self.frequency_thresholds = frequency_thresholds
        self.monetary_thresholds = monetary_thresholds
        self.monetary_quantiles = monetary_quantiles
        self.trend_band = trend_band
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._joined_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()
        self._joined_df = None

    # --------------------------------------------------- integration & cleansing
    def data_integration(self):
        """Cleanse, join and filter the loaded tables. Returns one row per valid transaction."""
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded; call load_data first")

        # Store dimension: fill missing brand, filter high-value stores and domain types.
        store = self._store_df.copy()
        brand = store["brand_name"]
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        store.loc[blank, "brand_name"] = UNKNOWN_BRAND
        store = store[
            (store["a_value_type"] == HIGH_VALUE_TYPE)
            & (store["private_domain_type"].isin(VALID_DOMAIN_TYPES))
        ]
        store = store.drop_duplicates(subset=["store_key"])
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # Sales detail: remove NULL amounts, parse types.
        sales = self._sales_df.copy()
        sales = sales.dropna(subset=["amount"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["trans_date"])

        # Multi-table join: sales <-> store via store_key, sales <-> warehouse via biz_id.
        df = sales.merge(store, on="store_key", how="inner")
        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"])
        df = df.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering: non-positive amounts and transactions before store opening.
        mask = (df["amount"] > 0) & (df["trans_date"] >= df["opening_date"])
        df = df[mask]

        # Deduplication on composite key, keeping the latest transaction record.
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        df = df.sort_values(["store_id", "trans_date"], kind="mergesort").reset_index(drop=True)

        self._joined_df = df
        return df.copy()

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days to now), frequency and monetary (monthly averages)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df.empty:
            return pd.DataFrame(columns=columns)
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = data["amount"].astype(float)

        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = datetime.now()
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (pd.Timestamp(now) - agg["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame({
            "store_id": agg["store_id"].to_numpy(),
            "recency": recency.to_numpy(),
            "frequency": (agg["tx_count"] / months).to_numpy(dtype=float),
            "monetary": (agg["total_amount"] / months).to_numpy(dtype=float),
        })
        return result

    # ------------------------------------------------------ time-series decomposition
    def time_series_decomposition(self, df):
        """One row per store with trend, seasonal and residual of the monthly average amount."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df.empty:
            return pd.DataFrame(columns=columns)
        rows = []
        for store_id, g in df[["store_id", "trans_date", "amount"]].groupby("store_id"):
            dates = pd.DatetimeIndex(pd.to_datetime(g["trans_date"]))
            series = pd.Series(g["amount"].to_numpy(dtype=float), index=dates).sort_index()
            monthly = series.resample("MS").mean()
            monthly = monthly.interpolate(method="linear", limit_direction="both")
            monthly = monthly.fillna(monthly.mean())
            trend, seasonal, residual = _stl_decompose(monthly.to_numpy(), STL_PERIOD)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """
        value_tag rules (relative gap g = (trend - monetary) / monetary):
          g >  trend_band         -> "Growth High Value"
          -trend_band <= g <= band -> "Stable High Value"
          g < -trend_band         -> "Potential High Value"
        """
        columns = ["store_id", "value_tag"]
        if rfm_df.empty:
            return pd.DataFrame(columns=columns)
        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        monetary = merged["monetary"].astype(float)
        trend = merged["trend"].astype(float)
        denom = monetary.abs().replace(0, np.nan)
        growth = ((trend - monetary) / denom).replace([np.inf, -np.inf], np.nan).fillna(0.0)
        band = self.trend_band
        tags = np.select(
            [growth > band, growth >= -band],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------- RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        df = rfm_df.copy().reset_index(drop=True)
        recency = df["recency"].to_numpy(dtype=float)
        frequency = df["frequency"].to_numpy(dtype=float)
        monetary = df["monetary"].to_numpy(dtype=float)

        best_r, mid_r = self.recency_thresholds
        r_score = np.where(recency <= best_r, 3, np.where(recency <= mid_r, 2, 1))

        mid_f, high_f = self.frequency_thresholds
        f_score = np.where(frequency >= high_f, 3, np.where(frequency >= mid_f, 2, 1))

        if self.monetary_thresholds is not None:
            mid_m, high_m = self.monetary_thresholds
        elif len(monetary) > 0:
            q_low, q_high = self.monetary_quantiles
            mid_m = float(np.quantile(monetary, q_low))
            high_m = float(np.quantile(monetary, q_high))
        else:
            mid_m, high_m = 0.0, 0.0
        m_score = np.where(monetary >= high_m, 3, np.where(monetary >= mid_m, 2, 1))

        df["R_score"] = r_score.astype(int)
        df["F_score"] = f_score.astype(int)
        df["M_score"] = m_score.astype(int)
        segments = [
            SEGMENT_BY_FLAGS[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        df["segment"] = segments
        return df

    # ------------------------------------------------------------- statistics
    def segment_statistics(self, processed_df):
        """Store-count and amount-contribution proportions per segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if processed_df.empty:
            return pd.DataFrame(columns=columns)
        stores = processed_df.drop_duplicates(subset=["store_id"])
        counts = stores.groupby("segment").size().rename("store_count")
        amounts = processed_df.groupby("segment")["amount"].sum().rename("amount_total")
        stats = pd.concat([counts, amounts], axis=1).fillna(0).reset_index()
        total_stores = stats["store_count"].sum()
        total_amount = stats["amount_total"].sum()
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = stats["amount_total"] / total_amount if total_amount else 0.0
        stats["segment"] = pd.Categorical(stats["segment"], categories=SEGMENT_ORDER, ordered=True)
        stats = stats.sort_values("segment").reset_index(drop=True)
        stats["segment"] = stats["segment"].astype(str)
        return stats[columns]

    # ------------------------------------------------------------- full pipeline
    def process_all(self):
        """Whole pipeline on the loaded data. One row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=list(df.columns) + PROCESSED_EXTRA_COLUMNS)

        metrics_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(rfm, on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + date_str
        )
        return result.reset_index(drop=True)
