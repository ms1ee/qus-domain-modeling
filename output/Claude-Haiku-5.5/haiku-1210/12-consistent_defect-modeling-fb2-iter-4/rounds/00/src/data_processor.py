"""Data cleansing, RFM metrics, STL decomposition, segmentation and pipeline."""

import numpy as np
import pandas as pd
from datetime import datetime


HIGH_VALUE_TYPES = ("High", "High Value")
PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
UNKNOWN_BRAND = "Unknown Brand"

# Configurable industry-style thresholds
DEFAULT_THRESHOLDS = {
    "recency_high_weeks": 4.0,    # weeks since last transaction <= this -> R score 3
    "recency_low_weeks": 12.0,    # weeks since last transaction > this -> R score 1
    "frequency_high": 2.0,        # average monthly transactions >= this -> F score 3
    "frequency_low": 1.0,         # average monthly transactions < this -> F score 1
    "monetary_high": 2500.0,      # average monthly amount >= this -> M score 3
    "monetary_low": 1000.0,       # average monthly amount < this -> M score 1
}

# Relative slope (trend change per month / average monthly amount) tolerance for value tags
TREND_TOLERANCE = 0.01

# (R high, F high, M high) -> segment name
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

SEGMENT_NAMES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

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
    "trend",
    "seasonal",
    "residual",
    "segment",
    "value_tag",
    "detail_link",
]


def _moving_average(x, period):
    """Centered moving average with edge handling (simplified STL trend filter)."""
    return pd.Series(x).rolling(window=period, center=True, min_periods=1).mean().to_numpy()


def _simple_stl(y):
    """
    Simplified STL decomposition implemented with numpy/pandas.
    Returns (trend_slope, last_seasonal, last_residual).
    The trend is estimated by a centered moving average, the seasonal component by
    averaging detrended values per position in the cycle, iterated twice (inner loop).
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return np.nan, np.nan, np.nan

    if n < 4:
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
    else:
        period = 12 if n >= 24 else max(2, n // 2)
        seasonal = np.zeros(n)
        trend = np.zeros(n)
        pos = np.arange(n) % period
        for _ in range(2):
            deseason = y - seasonal
            trend = _moving_average(deseason, period)
            detrended = y - trend
            profile = np.zeros(period)
            for p in range(period):
                mask = pos == p
                profile[p] = detrended[mask].mean() if np.any(mask) else 0.0
            profile -= profile.mean()
            seasonal = profile[pos]

    residual = y - trend - seasonal
    slope = float(np.polyfit(np.arange(n), trend, 1)[0]) if n > 1 else 0.0
    return slope, float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Runs cleansing, feature engineering, RFM segmentation and the full pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.thresholds = dict(DEFAULT_THRESHOLDS)

    # ------------------------------------------------------------------ setup
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def set_thresholds(self, **kwargs):
        """Override configurable segmentation thresholds."""
        for key, value in kwargs.items():
            if key not in self.thresholds:
                raise KeyError(f"Unknown threshold: {key}")
            self.thresholds[key] = float(value)

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------ integration/clean
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        self._check_loaded()

        stores = self.store_df.copy()
        brand = stores["brand_name"]
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.where(~blank, UNKNOWN_BRAND)
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores = stores[stores["a_value_type"].isin(HIGH_VALUE_TYPES)]
        stores = stores[stores["private_domain_type"].isin(PRIVATE_DOMAIN_TYPES)]
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores.drop_duplicates(subset=["store_key"])

        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key", "biz_id"])

        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])

        df = sales.merge(stores, on="store_key", how="inner")
        df = df.merge(warehouse, on="biz_id", how="inner")

        # outlier filtering
        df = df[df["amount"] > 0]
        df = df[df["trans_date"] >= df["opening_date"]]

        # deduplication on composite key, keeping first row after trans_date desc sort
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        df = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return df.reset_index(drop=True)

    # --------------------------------------------------------------- helpers
    @staticmethod
    def _prepare(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        return data

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (avg monthly transactions),
        monetary (avg monthly transaction amount)."""
        data = self._prepare(df)
        now = pd.Timestamp(datetime.now())
        rows = []
        for store_id, g in data.groupby("store_id"):
            first = g["trans_date"].min()
            last = g["trans_date"].max()
            recency = int((now - last).days)
            months = max((last - first).days / 30.0, 1.0)
            frequency = len(g) / months
            monetary = float(g["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=["store_id", "recency", "frequency", "monetary"])

    # --------------------------------------------------------- decomposition
    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual.
        trend: slope of the STL trend component (change per month),
        seasonal: last seasonal value, residual: last residual value."""
        data = self._prepare(df)
        rows = []
        for store_id, g in data.groupby("store_id"):
            monthly = (
                g.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            )
            slope, seasonal, residual = _simple_stl(monthly.to_numpy())
            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=["store_id", "trend", "seasonal", "residual"])

    # ----------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from RFM monetary and STL trend."""
        if rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])
        base = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]] if not decomp_df.empty
            else pd.DataFrame(columns=["store_id", "trend"]),
            on="store_id",
            how="left",
        )
        trend = base["trend"].fillna(0.0).to_numpy(dtype=float)
        monetary = np.maximum(base["monetary"].to_numpy(dtype=float), 1e-9)
        rel = trend / monetary
        tags = np.where(
            rel > TREND_TOLERANCE,
            "Growth High Value",
            np.where(rel < -TREND_TOLERANCE, "Potential High Value", "Stable High Value"),
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    # ---------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy()
        t = self.thresholds
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        weeks = out["recency"].to_numpy(dtype=float) / 7.0
        freq = out["frequency"].to_numpy(dtype=float)
        mon = out["monetary"].to_numpy(dtype=float)

        out["R_score"] = np.select(
            [weeks <= t["recency_high_weeks"], weeks > t["recency_low_weeks"]],
            [3, 1],
            default=2,
        ).astype(int)
        out["F_score"] = np.select(
            [freq >= t["frequency_high"], freq < t["frequency_low"]],
            [3, 1],
            default=2,
        ).astype(int)
        out["M_score"] = np.select(
            [mon >= t["monetary_high"], mon < t["monetary_low"]],
            [3, 1],
            default=2,
        ).astype(int)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (bool(r == 3), bool(f == 3), bool(m == 3))
            segments.append(SEGMENT_MAP[key])
        out["segment"] = segments
        return out

    # -------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        ts = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(ts)
        decomp = self.time_series_decomposition(ts)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(decomp, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d.strftime('%Y-%m-%d')}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        return result.reset_index(drop=True)

    # ------------------------------------------------------------ statistics
    @staticmethod
    def segment_statistics(processed_df):
        """Store count proportion and amount contribution proportion per segment."""
        columns = ["segment", "store_count_proportion", "amount_contribution_proportion"]
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(columns=columns)
        total_stores = processed_df["store_id"].nunique()
        total_amount = float(processed_df["amount"].sum())
        grouped = (
            processed_df.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount=("amount", "sum"))
            .reset_index()
        )
        grouped["store_count_proportion"] = grouped["store_count"] / max(total_stores, 1)
        grouped["amount_contribution_proportion"] = (
            grouped["amount"] / total_amount if total_amount else 0.0
        )
        return grouped[columns].sort_values("segment").reset_index(drop=True)
