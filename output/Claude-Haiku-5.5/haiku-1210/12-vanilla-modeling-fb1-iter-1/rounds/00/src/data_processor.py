"""Data integration, cleansing, RFM analysis, STL-style decomposition and value tagging."""

from datetime import datetime

import numpy as np
import pandas as pd

TARGET_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

SEASONAL_PERIOD = 12          # months
GROWTH_RATIO = 1.05           # trend / monetary >= 1.05 -> Growth
STABLE_RATIO_LOW = 0.95       # trend / monetary >= 0.95 -> Stable
RECENCY_ACTIVE_DAYS = 90      # recency beyond this -> Potential

# Configurable industry thresholds for RFM tiers.
RFM_THRESHOLDS = {
    "recency_high_max_days": 30,     # recency <= 30 days -> score 3
    "recency_medium_max_days": 90,   # recency <= 90 days -> score 2
    "frequency_high_min": 4.0,       # avg monthly transactions >= 4 -> score 3
    "frequency_medium_min": 2.0,     # avg monthly transactions >= 2 -> score 2
    "monetary_high_min": 5000.0,     # avg monthly amount >= 5000 -> score 3
    "monetary_medium_min": 1000.0,   # avg monthly amount >= 1000 -> score 2
}

# Keys are (R_high, F_high, M_high); a dimension is "high" only at score 3.
SEGMENT_MAP = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}
SEGMENT_NAMES = tuple(SEGMENT_MAP.values())

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


def _recency_score(days):
    if days <= RFM_THRESHOLDS["recency_high_max_days"]:
        return 3
    if days <= RFM_THRESHOLDS["recency_medium_max_days"]:
        return 2
    return 1


def _frequency_score(value):
    if value >= RFM_THRESHOLDS["frequency_high_min"]:
        return 3
    if value >= RFM_THRESHOLDS["frequency_medium_min"]:
        return 2
    return 1


def _monetary_score(value):
    if value >= RFM_THRESHOLDS["monetary_high_min"]:
        return 3
    if value >= RFM_THRESHOLDS["monetary_medium_min"]:
        return 2
    return 1


def _stl_like_decompose(y, period=SEASONAL_PERIOD):
    """Classical additive STL-style decomposition implemented with numpy.

    Returns (trend, seasonal, residual) arrays of the same length as y.
    Falls back to a mean-level model when there are fewer than two full periods.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty, empty
    if n < 2 * period:
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    # Centered 2 x period moving average (period is even).
    weights = np.r_[0.5, np.ones(period - 1), 0.5] / period
    ma = np.convolve(y, weights, mode="valid")
    pad = n - len(ma)
    left = pad // 2
    right = pad - left
    trend_raw = np.r_[np.full(left, np.nan), ma, np.full(right, np.nan)]
    trend = pd.Series(trend_raw).interpolate(limit_direction="both").to_numpy()

    detrended = y - trend
    seasonal_means = np.array(
        [np.nanmean(detrended[i::period]) for i in range(period)]
    )
    seasonal_means = seasonal_means - seasonal_means.mean()
    seasonal = np.array([seasonal_means[i % period] for i in range(n)])
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _value_tag(recency, monetary, trend):
    if recency > RECENCY_ACTIVE_DAYS:
        return "Potential High Value"
    if pd.isna(trend) or monetary <= 0:
        ratio = 1.0
    else:
        ratio = trend / monetary
    if ratio >= GROWTH_RATIO:
        return "Growth High Value"
    if ratio >= STABLE_RATIO_LOW:
        return "Stable High Value"
    return "Potential High Value"


class DataProcessor:
    """Runs the full cleansing, feature engineering and segmentation pipeline."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        required = {
            "store": (store_df, ["store_key", "store_id", "brand_name", "org_path",
                                 "private_domain_type", "a_value_type", "opening_date"]),
            "sales": (sales_df, ["trans_date", "store_key", "amount", "biz_id"]),
            "warehouse": (warehouse_df, ["biz_id", "git_repo"]),
        }
        for name, (df, cols) in required.items():
            if df is None:
                raise ValueError(f"{name} table is None")
            missing = [c for c in cols if c not in df.columns]
            if missing:
                raise ValueError(f"{name} table is missing columns: {missing}")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration/cleaning
    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._check_loaded()

        store = self._store_df.copy()
        sales = self._sales_df.copy()
        warehouse = self._warehouse_df.copy()

        # Missing value handling for store dimension.
        brand = store["brand_name"]
        empty_brand = brand.isna() | (brand.astype(str).str.strip() == "")
        store.loc[empty_brand, "brand_name"] = DEFAULT_BRAND_NAME
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store.drop_duplicates(subset=["store_key"], keep="first")

        # Conditional filtering on stores.
        store = store[
            (store["a_value_type"] == TARGET_VALUE_TYPE)
            & (store["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        ]

        # Sales preparation and NULL amount removal.
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        warehouse = warehouse.drop_duplicates(subset=["biz_id"], keep="first")

        # Multi-table join: store <-> sales via store_key, sales <-> warehouse via biz_id.
        joined = sales.merge(store, on="store_key", how="inner")
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering.
        joined = joined[joined["amount"] > 0]
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Deduplication: keep the latest record (first after trans_date descending).
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        joined = joined.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return joined

    # --------------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), average monthly frequency and average monthly amount."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date"])

        now = datetime.now()
        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            recency = max(0, int((now - last).days))
            months = max(1.0, (last - first).days / 30.0)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    # ------------------------------------------------------- time series decomposition
    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.

        Returns one row per store with the latest trend, seasonal and residual values.
        """
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date"])
        data["month"] = data["trans_date"].dt.to_period("M")

        monthly = data.groupby(["store_id", "month"])["amount"].sum().reset_index()

        rows = []
        for store_id, group in monthly.groupby("store_id"):
            group = group.sort_values("month")
            idx = pd.period_range(group["month"].min(), group["month"].max(), freq="M")
            series = (
                group.set_index("month")["amount"].reindex(idx).fillna(0.0).to_numpy(dtype=float)
            )
            trend, seasonal, residual = _stl_like_decompose(series, SEASONAL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    # ----------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM metrics and STL trend into value_tag per store."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "recency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
        else:
            trend_df = pd.DataFrame({"store_id": [], "trend": []})
        merged = base.merge(trend_df, on="store_id", how="left")
        merged["value_tag"] = [
            _value_tag(r, m, t)
            for r, m, t in zip(merged["recency"], merged["monetary"], merged["trend"])
        ]
        return merged[cols].reset_index(drop=True)

    # --------------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 and map to one of 8 segment types."""
        columns = ["store_id", "recency", "frequency", "monetary",
                   "R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        out = rfm_df[RFM_COLUMNS].copy().reset_index(drop=True)
        out["R_score"] = out["recency"].map(_recency_score).astype(int)
        out["F_score"] = out["frequency"].map(_frequency_score).astype(int)
        out["M_score"] = out["monetary"].map(_monetary_score).astype(int)

        keys = zip(
            (out["R_score"] == 3).astype(int),
            (out["F_score"] == 3).astype(int),
            (out["M_score"] == 3).astype(int),
        )
        out["segment"] = [SEGMENT_MAP[(int(r), int(f), int(m))] for r, f, m in keys]
        return out[columns]

    def segment_statistics(self, processed_df):
        """Store count proportion and amount contribution proportion per segment type."""
        columns = ["segment", "store_count", "store_count_proportion",
                   "amount_total", "amount_contribution_proportion"]
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(columns=columns)

        stores = processed_df.drop_duplicates(subset=["store_id"])[["store_id", "segment"]]
        store_counts = stores["segment"].value_counts().reindex(SEGMENT_NAMES, fill_value=0)
        total_stores = max(1, int(store_counts.sum()))

        amounts = processed_df.groupby("segment")["amount"].sum().reindex(SEGMENT_NAMES, fill_value=0.0)
        total_amount = float(amounts.sum())

        rows = []
        for name in SEGMENT_NAMES:
            count = int(store_counts[name])
            amt = float(amounts[name])
            rows.append(
                {
                    "segment": name,
                    "store_count": count,
                    "store_count_proportion": count / total_stores,
                    "amount_total": amt,
                    "amount_contribution_proportion": (amt / total_amount) if total_amount > 0 else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------ pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        result_columns = list(integrated.columns) + PROCESSED_EXTRA_COLUMNS

        if integrated.empty:
            return pd.DataFrame(columns=result_columns)

        metric_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.copy()
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result = result.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={pd.Timestamp(d).strftime('%Y-%m-%d')}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        return result.reset_index(drop=True)
