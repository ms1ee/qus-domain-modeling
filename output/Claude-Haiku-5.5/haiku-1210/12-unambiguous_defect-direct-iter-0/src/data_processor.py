"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
RELEVANT_DOMAIN_TYPES = ["Membership", "Mini Program"]
UNKNOWN_BRAND = "Unknown Brand"
STL_PERIOD = 12  # monthly data, yearly seasonality

# Configurable industry thresholds.
# recency: days since last transaction (smaller is better) -> score 3 if <= high, 2 if <= mid, else 1
# frequency: average monthly transactions (larger is better) -> score 3 if >= high, 2 if >= mid, else 1
# monetary: average monthly transaction amount (larger is better) -> score 3 if >= high, 2 if >= mid, else 1
RFM_THRESHOLDS = {
    "recency": {"high": 30, "mid": 90},
    "frequency": {"high": 2, "mid": 1},
    "monetary": {"high": 5000, "mid": 2000},
}

# key: (R is high, F is high, M is high) where "high" means score 3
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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
OUTPUT_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "sales_key_placeholder",
]


class DataProcessor:
    """Runs the high-value store analytics pipeline."""

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = self._copy_thresholds(rfm_thresholds or RFM_THRESHOLDS)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    @staticmethod
    def _copy_thresholds(th):
        return {k: dict(v) for k, v in th.items()}

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def data_integration(self) -> pd.DataFrame:
        """Join store, sales and warehouse tables and keep high-value stores
        of the relevant private domain types."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data not loaded. Call load_data() first.")

        store = self.store_df
        store = store[
            (store["a_value_type"] == HIGH_VALUE_TYPE)
            & (store["private_domain_type"].isin(RELEVANT_DOMAIN_TYPES))
        ]
        merged = self.sales_df.merge(store, on="store_key", how="inner")
        merged = merged.merge(self.warehouse_df, on="biz_id", how="inner")
        return merged.reset_index(drop=True)

    def _cleanse(self, df: pd.DataFrame) -> pd.DataFrame:
        """Missing-value handling, outlier filtering and deduplication."""
        if df is None or df.empty:
            return pd.DataFrame(columns=list(df.columns) if df is not None else [])

        d = df.copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["opening_date"] = pd.to_datetime(d["opening_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        # Missing values
        d["brand_name"] = d["brand_name"].replace("", np.nan).fillna(UNKNOWN_BRAND)
        d = d.dropna(subset=["amount"])

        # Outliers: non-positive amounts or transactions before opening date
        d = d[(d["amount"] > 0) & (d["trans_date"] >= d["opening_date"])]

        # Deduplication on composite key, keeping latest record (trans_date desc, first row)
        d = d.sort_values("trans_date", ascending=False, kind="mergesort")
        d = d.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        d = d.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return d.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """One row per store: store_id, recency (days), frequency (avg monthly
        transactions), monetary (avg monthly transaction amount)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["amount"])
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        g = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        months = ((g["last_date"] - g["first_date"]).dt.days / 30).clip(lower=1)
        recency = (now - g["last_date"]).dt.days

        result = pd.DataFrame(
            {
                "store_id": g["store_id"],
                "recency": recency.astype(float),
                "frequency": (g["tx_count"] / months).astype(float),
                "monetary": (g["total_amount"] / months).astype(float),
            }
        )
        return result.reset_index(drop=True)

    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """STL-style decomposition of each store's monthly average transaction
        amount. Returns the last-point trend, seasonal and residual values."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["amount"])

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = (
                g.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .mean()
            )
            if monthly.empty:
                continue
            full_idx = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            monthly = monthly.reindex(full_idx).interpolate(limit_direction="both")
            values = monthly.to_numpy(dtype=float)
            if np.all(np.isnan(values)):
                continue
            values = np.where(np.isnan(values), np.nanmean(values), values)

            trend, seasonal, residual = self._stl(values, STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    @staticmethod
    def _stl(y: np.ndarray, period: int):
        """Simplified STL decomposition using numpy and pandas only.

        Trend: centered moving average (LOESS-like smoothing) of the
        deseasonalized series. Seasonal: mean of detrended values per
        position in the cycle, centered to zero mean. Residual: the rest.
        Short series fall back to a linear trend with zero seasonality.
        """
        n = len(y)
        if n == 0:
            z = np.zeros(0)
            return z, z, z

        if n < 2 * period:
            x = np.arange(n, dtype=float)
            if n >= 2:
                slope, intercept = np.polyfit(x, y, 1)
                trend = slope * x + intercept
            else:
                trend = y.astype(float).copy()
            seasonal = np.zeros(n)
            residual = y - trend - seasonal
            return trend, seasonal, residual

        trend = np.zeros(n)
        seasonal = np.zeros(n)
        pos = np.arange(n) % period
        for _ in range(2):
            detrended = y - trend
            seas_means = np.array(
                [detrended[pos == p].mean() for p in range(period)]
            )
            seas_means = seas_means - seas_means.mean()
            seasonal = seas_means[pos]
            deseasonalized = y - seasonal
            trend = (
                pd.Series(deseasonalized)
                .rolling(window=period, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """One row per store with value_tag derived from monetary value and trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        trend_map = dict(zip(decomp_df["store_id"], decomp_df["trend"])) if decomp_df is not None and not decomp_df.empty else {}
        store_ids = rfm_df["store_id"].tolist()
        monetary = rfm_df["monetary"].astype(float).to_numpy()
        trends = np.array([float(trend_map.get(s, 0.0)) for s in store_ids])
        median = np.median(monetary)

        tags = []
        for m, t in zip(monetary, trends):
            if m >= median and t > 0:
                tags.append("Growth High Value")
            elif m >= median:
                tags.append("Stable High Value")
            else:
                tags.append("Potential High Value")

        return pd.DataFrame({"store_id": store_ids, "value_tag": tags}, columns=TAG_COLUMNS)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Adds R_score, F_score, M_score (1-3) and segment."""
        d = rfm_df.copy() if rfm_df is not None else pd.DataFrame(columns=RFM_COLUMNS)
        th = self.rfm_thresholds

        rec = d["recency"].to_numpy(dtype=float) if len(d) else np.array([], dtype=float)
        freq = d["frequency"].to_numpy(dtype=float) if len(d) else np.array([], dtype=float)
        mon = d["monetary"].to_numpy(dtype=float) if len(d) else np.array([], dtype=float)

        r_score = np.select(
            [rec <= th["recency"]["high"], rec <= th["recency"]["mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        f_score = np.select(
            [freq >= th["frequency"]["high"], freq >= th["frequency"]["mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        m_score = np.select(
            [mon >= th["monetary"]["high"], mon >= th["monetary"]["mid"]],
            [3, 2],
            default=1,
        ).astype(int)

        keys = zip(r_score == 3, f_score == 3, m_score == 3)
        segments = [SEGMENT_MAP[k] for k in keys]

        d["R_score"] = r_score
        d["F_score"] = f_score
        d["M_score"] = m_score
        d["segment"] = segments
        return d.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Full pipeline
    # ------------------------------------------------------------------
    def process_all(self) -> pd.DataFrame:
        """Run the whole pipeline; one row per cleansed transaction."""
        integrated = self.data_integration()
        cleansed = self._cleanse(integrated)

        if cleansed.empty:
            return pd.DataFrame(columns=self._result_columns())

        sales_part = cleansed[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(sales_part)
        seg = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(sales_part)
        tags = self.generate_value_tags(seg, decomp)

        result = cleansed.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/"
            + result["store_id"].astype(str)
            + "/"
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result.reset_index(drop=True)

    def _result_columns(self):
        base = []
        if self.store_df is not None:
            base += list(self.store_df.columns)
        if self.sales_df is not None:
            base += [c for c in self.sales_df.columns if c not in base]
        if self.warehouse_df is not None:
            base += [c for c in self.warehouse_df.columns if c not in base]
        extra = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
        return base + [c for c in extra if c not in base]
