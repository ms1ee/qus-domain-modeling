"""Data cleansing, feature engineering, RFM segmentation and pipeline logic."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ["High"]
ALLOWED_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_GIT_REPO = "unknown"
DETAIL_LINK_TEMPLATE = "repo://{git_repo}/detail?store_id={store_id}&date={trans_date}"

SEASONAL_PERIOD = 12
TREND_THRESHOLD = 0.05  # relative monthly trend slope threshold for value tags

# Configurable industry-style thresholds.
# Recency: weeks since last transaction (smaller is better).
# Frequency: average monthly transaction count (larger is better).
# Monetary: average monthly transaction amount (larger is better).
RFM_THRESHOLDS = {
    "recency_weeks": {"high": 4, "medium": 12},
    "frequency": {"high": 4, "medium": 2},
    "monetary": {"high": 500.0, "medium": 150.0},
}

# (R is high, F is high, M is high) -> segment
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
SEGMENTED_COLUMNS = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]


def _stl_like_decompose(values, period=SEASONAL_PERIOD):
    """Lightweight STL-style decomposition using only numpy/pandas.

    Trend: centered moving average (LOESS-like smoothing) when enough history
    exists, otherwise a linear fit. Seasonal: mean detrended value per period
    position, centered. Residual: observed - trend - seasonal.

    Returns a dict with the trend slope (per period), the last seasonal value
    and the last residual value.
    """
    y = np.asarray(values, dtype=float)
    n = y.size
    if n == 0:
        return {"trend_slope": 0.0, "seasonal": 0.0, "residual": 0.0}

    t = np.arange(n, dtype=float)
    if period >= 2 and n >= 2 * period:
        trend = (
            pd.Series(y)
            .rolling(window=period, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        detrended = y - trend
        pattern = np.array([detrended[i::period].mean() for i in range(period)])
        pattern = pattern - pattern.mean()
        seasonal = pattern[np.arange(n) % period]
    else:
        if n >= 2:
            slope, intercept = np.polyfit(t, y, 1)
            trend = slope * t + intercept
        else:
            trend = y.copy()
        seasonal = np.zeros(n)

    residual = y - trend - seasonal
    trend_slope = float(np.polyfit(t, trend, 1)[0]) if n >= 2 else 0.0
    return {
        "trend_slope": trend_slope,
        "seasonal": float(seasonal[-1]),
        "residual": float(residual[-1]),
    }


class DataProcessor:
    """Loads simulated tables and runs the cleansing / analytics pipeline."""

    def __init__(self, rfm_thresholds=None):
        self.thresholds = copy.deepcopy(RFM_THRESHOLDS)
        if rfm_thresholds:
            for key, value in rfm_thresholds.items():
                if key in self.thresholds and isinstance(value, dict):
                    self.thresholds[key].update(value)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self._integrated = None
        self._processed = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None
        self._integrated = None
        self._processed = None

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data not loaded; call load_data() first.")

    # ------------------------------------------------------------------
    # Multi-table integration (join + conditional filtering)
    # ------------------------------------------------------------------
    @staticmethod
    def _filter_stores(store_df):
        stores = store_df.copy()
        value_type = stores["a_value_type"].astype(str).str.strip()
        domain = stores["private_domain_type"].astype(str).str.strip()
        mask = value_type.isin(HIGH_VALUE_TYPES) & domain.isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        stores = stores[mask]
        # The store dimension must have one row per store_key so that the
        # join does not fan out sales rows.
        return stores.drop_duplicates(subset=["store_key"], keep="first")

    def data_integration(self):
        """Join store dimension with sales (store_key) and warehouse (biz_id).

        Only conditional filtering on stores is applied here; cleansing and
        deduplication happen in process_all().
        """
        self._require_loaded()
        stores = self._filter_stores(self.store_df)

        # The store dimension is authoritative for store_id on the joined rows.
        sales_join = self.sales_df.drop(
            columns=[c for c in ["store_id"] if c in self.sales_df.columns]
        )
        merged = sales_join.merge(
            stores, on="store_key", how="inner", validate="many_to_one"
        )

        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")
        merged = merged.merge(warehouse, on="biz_id", how="left", validate="many_to_one")

        merged = merged.reset_index(drop=True)
        self._integrated = merged
        return merged.copy()

    # ------------------------------------------------------------------
    # Cleansing and deduplication (applied in the pipeline)
    # ------------------------------------------------------------------
    def _cleanse(self, integrated):
        df = integrated.copy()

        # Missing brand names
        brand = df["brand_name"]
        empty = brand.isna() | brand.astype(str).str.strip().eq("")
        df.loc[empty, "brand_name"] = DEFAULT_BRAND_NAME

        # NULL amounts and abnormal (<= 0) amounts
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        df["trans_date"] = pd.to_datetime(df["trans_date"], errors="coerce")
        df["opening_date"] = pd.to_datetime(df["opening_date"], errors="coerce")
        df = df.dropna(subset=["amount", "trans_date"])
        df = df[df["amount"] > 0]

        # Transactions before the store opening date
        df = df[df["trans_date"] >= df["opening_date"]]

        # Deduplication on (biz_id, trans_date, store_id), keeping the latest first
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        df["git_repo"] = df["git_repo"].fillna(DEFAULT_GIT_REPO)
        return df.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)

    @staticmethod
    def _prepare_sales(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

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

        now = pd.Timestamp(datetime.now())
        grouped["recency"] = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(int)
        span_months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(
            lower=1.0
        )
        grouped["frequency"] = grouped["tx_count"] / span_months
        grouped["monetary"] = grouped["total_amount"] / span_months
        return grouped[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Time series decomposition
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data["month"] = data["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = data.groupby(["store_id", "month"])["amount"].sum()

        records = []
        for store_id in monthly.index.get_level_values("store_id").unique():
            series = monthly.loc[store_id].sort_index()
            full_index = pd.date_range(series.index.min(), series.index.max(), freq="MS")
            series = series.reindex(full_index, fill_value=0.0)
            comp = _stl_like_decompose(series.to_numpy(dtype=float), SEASONAL_PERIOD)
            records.append(
                {
                    "store_id": store_id,
                    "trend": comp["trend_slope"],
                    "seasonal": comp["seasonal"],
                    "residual": comp["residual"],
                }
            )
        return pd.DataFrame(records, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0

        trend = base["trend"].fillna(0.0).astype(float)
        monetary = base["monetary"].astype(float)
        scale = monetary.where(monetary > 0, 1.0)
        relative = trend / scale

        base["value_tag"] = np.select(
            [relative > TREND_THRESHOLD, relative < -TREND_THRESHOLD],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return base[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=SEGMENTED_COLUMNS)

        df = rfm_df[RFM_COLUMNS].copy().reset_index(drop=True)
        t = self.thresholds

        weeks = df["recency"].astype(float) / 7.0
        df["R_score"] = np.select(
            [weeks <= t["recency_weeks"]["high"], weeks <= t["recency_weeks"]["medium"]],
            [3, 2],
            default=1,
        )
        freq = df["frequency"].astype(float)
        df["F_score"] = np.select(
            [freq >= t["frequency"]["high"], freq >= t["frequency"]["medium"]],
            [3, 2],
            default=1,
        )
        mon = df["monetary"].astype(float)
        df["M_score"] = np.select(
            [mon >= t["monetary"]["high"], mon >= t["monetary"]["medium"]],
            [3, 2],
            default=1,
        )

        df["segment"] = [
            SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        return df[SEGMENTED_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        integrated = self.data_integration()
        cleaned = self._cleanse(integrated)
        self._integrated = cleaned
        sales_part = cleaned[["store_id", "trans_date", "amount"]]

        rfm = self.calculate_rfm_metrics(sales_part)
        segmented = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(sales_part)
        tags = self.generate_value_tags(rfm, decomp)

        result = cleaned.merge(
            segmented[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        links = [
            DETAIL_LINK_TEMPLATE.format(
                git_repo=repo, store_id=sid, trans_date=d.strftime("%Y-%m-%d")
            )
            for repo, sid, d in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        result["detail_link"] = links
        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self._processed = result
        return result.copy()
