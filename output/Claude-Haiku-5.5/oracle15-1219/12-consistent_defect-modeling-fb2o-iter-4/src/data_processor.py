"""Data cleansing, feature engineering, RFM segmentation and STL-style
time-series decomposition for high-value store analytics.

Only pandas and numpy are used. The STL decomposition is implemented as a
simplified seasonal-trend decomposition (iterative moving-average trend,
cycle-subseries seasonal estimate, residual remainder).
"""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High Value", "High")
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
DEFAULT_REPO = "unknown_repo"
STL_PERIOD = 12
STL_ITERATIONS = 2

# Configurable industry thresholds used for RFM tiering (3 = best tier).
RFM_THRESHOLDS = {
    # recency in weeks: lower is better
    "recency_weeks": {"high": 12.0, "medium": 26.0},
    # average monthly transaction count: higher is better
    "frequency_monthly": {"high": 1.0, "medium": 0.5},
    # average monthly transaction amount: higher is better
    "monetary_monthly": {"high": 2000.0, "medium": 800.0},
}

# (R is high, F is high, M is high) -> segment name
SEGMENT_NAMES = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}

VALUE_TAG_GROWTH_RATIO = 1.05
VALUE_TAG_POTENTIAL_RATIO = 0.95

SALES_INPUT_COLUMNS = ["store_id", "trans_date", "amount"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
RFM_SEGMENT_COLUMNS = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
INTEGRATED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "biz_id",
    "trans_date",
    "amount",
    "git_repo",
]
RESULT_COLUMNS = INTEGRATED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _clean_brand(value):
    if isinstance(value, str) and value.strip():
        return value.strip()
    return DEFAULT_BRAND


def _tier_score(values, high, medium, higher_is_better=True):
    """Return 3/2/1 scores; 3 is the best tier."""
    v = np.asarray(values, dtype=float)
    if higher_is_better:
        return np.where(v >= high, 3, np.where(v >= medium, 2, 1))
    return np.where(v <= high, 3, np.where(v <= medium, 2, 1))


def _stl_decompose(y, period=STL_PERIOD, iterations=STL_ITERATIONS):
    """Simplified STL decomposition returning (trend, seasonal, residual) arrays."""
    y = np.asarray(y, dtype=float)
    n = y.size
    if n == 0:
        empty = np.zeros(0)
        return empty, empty, empty
    if n < 4:
        trend = y.copy()
        seasonal = np.zeros(n)
        return trend, seasonal, y - trend - seasonal

    period = min(period, max(2, n // 2))
    phase = np.arange(n) % period
    seasonal = np.zeros(n)
    trend = np.zeros(n)

    for _ in range(iterations):
        deseasoned = y - seasonal
        trend = (
            pd.Series(deseasoned)
            .rolling(window=period, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        detrended = y - trend
        cycle = np.zeros(period)
        for p in range(period):
            vals = detrended[phase == p]
            cycle[p] = vals.mean() if vals.size else 0.0
        # circular 3-point smoothing of the seasonal cycle (low-pass)
        cycle = (np.roll(cycle, 1) + cycle + np.roll(cycle, -1)) / 3.0
        cycle = cycle - cycle.mean()
        seasonal = cycle[phase]

    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Loads the raw tables, cleanses them and computes analytics features."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = (
            store_df.copy() if store_df is not None else pd.DataFrame()
        )
        self._sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self._warehouse_df = (
            warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        )

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Integration, cleansing and deduplication
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join, cleanse, deduplicate and filter the loaded tables."""
        self._check_loaded()

        # Store dimension: fill brand, filter high-value stores and domain types.
        store = self._store_df.copy()
        store["brand_name"] = store["brand_name"].apply(_clean_brand)
        store["opening_date"] = pd.to_datetime(
            store["opening_date"], errors="coerce"
        ).dt.normalize()
        store = store[
            store["a_value_type"].isin(HIGH_VALUE_TYPES)
            & store["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        ]
        store = store.drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: remove NULL amounts, normalise dates.
        sales = self._sales_df.copy()
        if "store_id" in sales.columns:
            sales = sales.drop(columns=["store_id"])
        sales["trans_date"] = pd.to_datetime(
            sales["trans_date"], errors="coerce"
        ).dt.normalize()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])

        # Link sales to the filtered stores via store_key.
        joined = sales.merge(store, on="store_key", how="inner")

        # Outlier filtering: amount <= 0 or trans_date before opening date.
        joined = joined[
            (joined["amount"] > 0)
            & joined["trans_date"].notna()
            & (joined["trans_date"] >= joined["opening_date"])
        ]

        # Deduplication on biz_id + trans_date + store_id, keep latest
        # (sorted by trans_date descending, keep first).
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )

        # Link to warehouse information via biz_id.
        wh = self._warehouse_df[["biz_id", "git_repo"]].drop_duplicates(
            subset=["biz_id"], keep="first"
        )
        joined = joined.merge(wh, on="biz_id", how="left")
        joined["git_repo"] = joined["git_repo"].fillna(DEFAULT_REPO)

        return joined[INTEGRATED_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary.

        recency   : days from the store's last transaction up to datetime.now()
        frequency : average monthly number of transactions
        monetary  : average monthly transaction amount (sum per month)
        Months are (last - first).days / 30, at least 1.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = df[SALES_INPUT_COLUMNS].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce").fillna(0.0)

        agg = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now())
        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["tx_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Time-series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.

        Returns one row per store with the trend, seasonal and residual
        components at the latest month.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = df[SALES_INPUT_COLUMNS].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce").fillna(0.0)
        d["month"] = d["trans_date"].dt.to_period("M").dt.to_timestamp()

        monthly = d.groupby(["store_id", "month"], as_index=False)["amount"].sum()

        rows = []
        for store_id, g in monthly.groupby("store_id"):
            g = g.sort_values("month")
            series = pd.Series(
                g["amount"].to_numpy(dtype=float),
                index=pd.DatetimeIndex(g["month"]),
            )
            full_index = pd.date_range(series.index.min(), series.index.max(), freq="MS")
            series = series.reindex(full_index).fillna(0.0)
            trend, seasonal, residual = _stl_decompose(series.to_numpy(dtype=float))
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )

        if not rows:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------ #
    # High-value attribute labels
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary value and STL trend into value_tag per store.

        trend / monetary >= 1.05 -> "Growth High Value"
        trend / monetary <= 0.95 -> "Potential High Value"
        otherwise                 -> "Stable High Value"
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            dec = decomp_df[["store_id", "trend"]]
        else:
            dec = pd.DataFrame({"store_id": [], "trend": []})
        merged = base.merge(dec, on="store_id", how="left")

        monetary = merged["monetary"].astype(float).to_numpy()
        trend = merged["trend"].astype(float).fillna(pd.Series(monetary)).to_numpy()
        safe_monetary = np.where(monetary > 0, monetary, 1.0)
        ratio = np.where(monetary > 0, trend / safe_monetary, 1.0)

        tags = np.select(
            [ratio >= VALUE_TAG_GROWTH_RATIO, ratio <= VALUE_TAG_POTENTIAL_RATIO],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame(
            {"store_id": merged["store_id"].to_numpy(), "value_tag": tags}
        )

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 (3 best) and assign one of 8 segments."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=RFM_SEGMENT_COLUMNS)

        df = rfm_df.copy().reset_index(drop=True)
        t = RFM_THRESHOLDS

        df["R_score"] = _tier_score(
            df["recency"].astype(float) / 7.0,
            t["recency_weeks"]["high"],
            t["recency_weeks"]["medium"],
            higher_is_better=False,
        )
        df["F_score"] = _tier_score(
            df["frequency"],
            t["frequency_monthly"]["high"],
            t["frequency_monthly"]["medium"],
        )
        df["M_score"] = _tier_score(
            df["monetary"],
            t["monetary_monthly"]["high"],
            t["monetary_monthly"]["medium"],
        )

        df["segment"] = [
            SEGMENT_NAMES[(int(r == 3), int(f == 3), int(m == 3))]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        return df

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=RESULT_COLUMNS)

        sales_view = integrated[SALES_INPUT_COLUMNS]
        rfm = self.calculate_rfm_metrics(sales_view)
        decomp = self.time_series_decomposition(sales_view)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d.strftime('%Y-%m-%d')}"
            for repo, sid, d in zip(
                result["git_repo"], result["store_id"], result["trans_date"]
            )
        ]
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return result[RESULT_COLUMNS].reset_index(drop=True)
