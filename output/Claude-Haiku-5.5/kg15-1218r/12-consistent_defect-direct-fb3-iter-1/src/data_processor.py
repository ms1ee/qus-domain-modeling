"""Data cleansing, feature engineering, RFM segmentation and the processing pipeline
for high-value retail store analytics.
"""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
TARGET_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
UNKNOWN_BRAND = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# Configurable RFM tier cut-offs (percentile ranks): bottom third = 1, middle = 2, top = 3.
RFM_TIER_CUTOFFS = (1.0 / 3.0, 2.0 / 3.0)
# Relative monthly trend (trend slope / average monthly amount) threshold for value tags.
VALUE_TAG_GROWTH_THRESHOLD = 0.02
# A store is considered recently active if last transaction is within this many days.
RECENT_DAYS_LIMIT = 90

STORE_REQUIRED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_REQUIRED_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_REQUIRED_COLUMNS = ["biz_id", "git_repo"]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]

# (R high, F high, M high) -> segment name. "High" means score 3.
SEGMENT_TABLE = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}


def stl_decompose(values, period=12, iterations=3):
    """Seasonal-trend decomposition of a regular series.

    A lightweight STL-style decomposition implemented with pandas/numpy only:
    iterated centred moving-average trend extraction, seasonal estimation by
    averaging detrended values per cycle position, and residual as remainder.
    Returns (trend, seasonal, residual) as numpy arrays.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    seasonal = np.zeros(n)

    if n == 0:
        return y.copy(), seasonal, seasonal.copy()

    if n < 2:
        trend = y.copy()
    elif n < 2 * period:
        # Not enough full cycles for a seasonal estimate: smooth only.
        window = min(3, n)
        trend = pd.Series(y).rolling(window, center=True, min_periods=1).mean().to_numpy()
    else:
        positions = np.arange(n) % period
        trend = np.zeros(n)
        for _ in range(iterations):
            trend = _centered_moving_average(y - seasonal, period)
            detrended = y - trend
            cycle = np.array(
                [detrended[positions == k].mean() for k in range(period)], dtype=float
            )
            cycle = cycle - cycle.mean()
            seasonal = cycle[positions]

    residual = y - trend - seasonal
    return np.asarray(trend, dtype=float), np.asarray(seasonal, dtype=float), np.asarray(residual, dtype=float)


def _centered_moving_average(x, period):
    s = pd.Series(np.asarray(x, dtype=float))
    if period % 2 == 1:
        ma = s.rolling(period, center=True).mean()
    else:
        # Classical 2 x period moving average for even seasonal periods.
        ma = s.rolling(period, center=True).mean().rolling(2, center=True).mean()
    return ma.bfill().ffill().to_numpy(dtype=float)


def _tier_scores(values, higher_is_better=True):
    """Map values to tier scores 1 (low), 2 (medium), 3 (high) by percentile rank."""
    s = pd.Series(np.asarray(values, dtype=float))
    if s.empty:
        return np.array([], dtype=int)
    if higher_is_better:
        ranks = s.rank(pct=True, method="average")
    else:
        ranks = (-s).rank(pct=True, method="average")
    low_cut, high_cut = RFM_TIER_CUTOFFS
    ranks = ranks.to_numpy()
    scores = np.where(
        ranks <= low_cut + 1e-9,
        1,
        np.where(ranks <= high_cut + 1e-9, 2, 3),
    )
    return scores.astype(int)


class DataProcessor:
    """Loads the simulated tables and runs integration, cleansing, feature engineering,
    RFM segmentation and value tagging."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        for name, df, required in (
            ("store_df", store_df, STORE_REQUIRED_COLUMNS),
            ("sales_df", sales_df, SALES_REQUIRED_COLUMNS),
            ("warehouse_df", warehouse_df, WAREHOUSE_REQUIRED_COLUMNS),
        ):
            if df is None:
                raise ValueError(f"{name} must not be None")
            missing = [c for c in required if c not in df.columns]
            if missing:
                raise ValueError(f"{name} is missing columns: {missing}")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("call load_data() before processing")

    # ------------------------------------------------------------------ #
    # Integration
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join the loaded tables and return the joined, filtered rows.

        * Store dimension: missing brand names are filled with 'Unknown Brand' and only
          high-value stores in the target private domains are kept.
        * Sales detail: records with NULL amount, non-positive amount, or a
          trans_date earlier than the store's opening_date are removed.
        * Joins: sales <-> stores on store_key (inner), sales <-> warehouse on biz_id
          (inner). The sales row order is preserved.
        """
        self._require_loaded()

        stores = self.store_df.copy()
        stores["store_key"] = pd.to_numeric(stores["store_key"], errors="coerce")
        brand = stores["brand_name"].astype("object")
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.where(~blank, UNKNOWN_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])
        stores = stores[
            stores["a_value_type"].isin(HIGH_VALUE_TYPES)
            & stores["private_domain_type"].isin(TARGET_PRIVATE_DOMAIN_TYPES)
        ]
        stores = stores.dropna(subset=["store_key"])
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")

        sales = self.sales_df.copy()
        sales["store_key"] = pd.to_numeric(sales["store_key"], errors="coerce")
        sales["biz_id"] = sales["biz_id"].astype(str).str.strip()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        # Avoid column-name collisions: the dimension tables are the source of truth
        # for their own columns.
        dim_cols = [c for c in stores.columns if c != "store_key"] + ["git_repo"]
        collide = [c for c in sales.columns if c in dim_cols]
        sales = sales.drop(columns=collide)

        warehouse = self.warehouse_df.copy()
        warehouse["biz_id"] = warehouse["biz_id"].astype(str).str.strip()
        warehouse = warehouse.drop_duplicates(subset=["biz_id"], keep="first")

        # Inner joins preserve the left (sales) row order.
        df = sales.merge(stores, on="store_key", how="inner")
        df = df.merge(warehouse, on="biz_id", how="inner")

        # Record-level validity filters on the sales detail.
        df = df.dropna(subset=["amount"])
        df = df[(df["amount"] > 0) & (df["trans_date"] >= df["opening_date"])]

        return df.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Cleansing
    # ------------------------------------------------------------------ #
    def cleanse_data(self, df):
        """Deduplicate the integrated rows on (biz_id, trans_date, store_id),
        keeping the latest record (first row after sorting trans_date descending)."""
        if df is None:
            return pd.DataFrame()
        if df.empty:
            return df.reset_index(drop=True)

        out = df.copy()
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        out = out.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return out

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _prepare_transactions(df):
        for col in ("store_id", "trans_date", "amount"):
            if col not in df.columns:
                raise ValueError(f"transaction data is missing column '{col}'")
        tx = df[["store_id", "trans_date", "amount"]].copy()
        tx["trans_date"] = pd.to_datetime(tx["trans_date"])
        tx["amount"] = pd.to_numeric(tx["amount"], errors="coerce")
        tx = tx.dropna(subset=["trans_date", "amount"])
        return tx.reset_index(drop=True)

    @staticmethod
    def _monthly_average(group):
        series = pd.Series(
            group["amount"].to_numpy(dtype=float),
            index=pd.DatetimeIndex(group["trans_date"]),
        ).sort_index()
        monthly = series.resample("MS").mean()
        monthly = monthly.interpolate(limit_direction="both").bfill().ffill()
        return monthly.to_numpy(dtype=float)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), monthly frequency and monthly monetary value."""
        tx = self._prepare_transactions(df)
        if tx.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = (
            tx.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        span_months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0)
        frequency = agg["tx_count"].astype(float) / span_months
        monetary = agg["total_amount"].astype(float) / span_months

        return pd.DataFrame(
            {
                "store_id": agg["store_id"].to_numpy(),
                "recency": recency.to_numpy(dtype=float),
                "frequency": frequency.to_numpy(dtype=float),
                "monetary": monetary.to_numpy(dtype=float),
            },
            columns=RFM_COLUMNS,
        )

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's average monthly transaction amount.

        Per store: trend = average month-over-month change of the trend component,
        seasonal = seasonal component of the latest month,
        residual = residual component of the latest month.
        """
        tx = self._prepare_transactions(df)
        if tx.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        rows = []
        for store_id, group in tx.groupby("store_id"):
            monthly = self._monthly_average(group)
            trend, seasonal, residual = stl_decompose(monthly, period=12)
            slope = float(np.mean(np.diff(trend))) if len(trend) > 1 else 0.0
            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM metrics and STL trend into a value_tag per store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        if decomp_df is not None and not decomp_df.empty:
            trend_map = dict(zip(decomp_df["store_id"], decomp_df["trend"].astype(float)))
        else:
            trend_map = {}

        store_ids = rfm_df["store_id"].to_numpy()
        trend = np.array([float(trend_map.get(s, 0.0)) for s in store_ids], dtype=float)
        monetary = np.abs(rfm_df["monetary"].to_numpy(dtype=float))
        monetary = np.clip(monetary, 1.0, None)
        relative = trend / monetary
        recent = rfm_df["recency"].to_numpy(dtype=float) <= RECENT_DAYS_LIMIT

        thr = VALUE_TAG_GROWTH_THRESHOLD
        growth = (relative > thr) & recent
        stable = (relative >= -thr) & recent & (~growth)
        value_tag = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": store_ids, "value_tag": value_tag}, columns=TAG_COLUMNS)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Add R/F/M tier scores (1-3, 3 best) and the 8-type segment label."""
        out = rfm_df.copy().reset_index(drop=True)
        if out.empty:
            for col in ("R_score", "F_score", "M_score"):
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        out["R_score"] = _tier_scores(out["recency"], higher_is_better=False)
        out["F_score"] = _tier_scores(out["frequency"], higher_is_better=True)
        out["M_score"] = _tier_scores(out["monetary"], higher_is_better=True)

        out["segment"] = [
            SEGMENT_TABLE[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ------------------------------------------------------------------ #
    # Full pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        joined = self.data_integration()
        df = self.cleanse_data(joined)
        result_columns = list(df.columns) + [
            "recency",
            "frequency",
            "monetary",
            "segment",
            "value_tag",
            "detail_link",
        ]
        if df.empty:
            return pd.DataFrame(columns=result_columns)

        tx_view = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(tx_view)
        decomp = self.time_series_decomposition(tx_view)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + date_str.astype(str)
        )
        return result.reset_index(drop=True)
