"""Data integration, cleansing, RFM analysis, STL decomposition and value tagging."""

import copy
import math
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
GROWTH_RATIO = 1.1
POTENTIAL_RATIO = 0.9
STL_SEASONAL_SPAN = 7
STL_INNER_ITERATIONS = 2
CANDIDATE_PERIODS = (12, 6, 2)

# Optional absolute industry thresholds. Used only when passed explicitly to
# DataProcessor(thresholds=...). By default, tiers are derived from the data
# (terciles of each RFM dimension) so that the store population is spread
# across the high/medium/low tiers.
# Recency is measured in weeks (lower is better); frequency is average monthly
# transactions and monetary is average monthly amount (higher is better).
# Score 3 = high tier, 2 = medium tier, 1 = low tier.
RFM_THRESHOLDS = {
    "recency_weeks": {3: 12.0, 2: 26.0},
    "frequency": {3: 1.0, 2: 0.5},
    "monetary": {3: 1000.0, 2: 300.0},
}

# Keys: (R is high, F is high, M is high)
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
SEGMENT_TYPES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
STATS_COLUMNS = [
    "segment_type",
    "store_count",
    "store_count_proportion",
    "amount_contribution_proportion",
]
RESULT_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "trans_date",
    "amount",
    "biz_id",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


# ---------------------------------------------------------------------------
# Numerical helpers: a compact STL implementation built on numpy only.
# ---------------------------------------------------------------------------

def _loess_smooth(y, span):
    """Local linear LOESS with tricube weights, evaluated at each input position."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    span = min(int(span), n)
    if n < 3 or span < 2:
        return y.copy()
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        d = np.abs(x - i)
        h = np.partition(d, span - 1)[span - 1]
        if h <= 0:
            h = 1.0
        u = d / h
        w = np.where(u < 1.0, (1.0 - u ** 3) ** 3, 0.0)
        sw = w.sum()
        if sw <= 0:
            out[i] = y[i]
            continue
        mx = (w * x).sum() / sw
        my = (w * y).sum() / sw
        var = (w * (x - mx) ** 2).sum()
        if var < 1e-12:
            out[i] = my
        else:
            slope = (w * (x - mx) * (y - my)).sum() / var
            out[i] = my + slope * (i - mx)
    return out


def _moving_average(x, window):
    return np.convolve(x, np.ones(window) / window, mode="valid")


def _odd_at_least_3(value):
    value = int(value)
    if value < 3:
        value = 3
    if value % 2 == 0:
        value += 1
    return value


def _stl(values, period, inner_iterations=STL_INNER_ITERATIONS):
    """Seasonal-Trend decomposition using LOESS (simplified, non-robust STL)."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    trend_span = _odd_at_least_3(
        math.ceil(1.5 * period / (1.0 - 1.5 / STL_SEASONAL_SPAN))
    )
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner_iterations):
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            if idx.size:
                cycle[idx] = _loess_smooth(detrended[idx], STL_SEASONAL_SPAN)
        low = _moving_average(cycle, period)
        low = _moving_average(low, period)
        low = _moving_average(low, 3)
        low = _loess_smooth(low, trend_span)
        pad = n - low.size
        left = pad // 2
        right = pad - left
        low_full = np.pad(low, (left, right), mode="edge")
        seasonal = cycle - low_full
        trend = _loess_smooth(y - seasonal, trend_span)
    residual = y - trend - seasonal
    return trend, seasonal, residual


def decompose_series(values):
    """Return (trend, seasonal, residual) arrays for a monthly series."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    period = None
    for candidate in CANDIDATE_PERIODS:
        if n >= 2 * candidate + 4:
            period = candidate
            break
    if period is None:
        trend = _loess_smooth(y, 5) if n >= 3 else y.copy()
        seasonal = np.zeros(n)
        residual = y - trend
        return trend, seasonal, residual
    return _stl(y, period)


# ---------------------------------------------------------------------------
# Data processor
# ---------------------------------------------------------------------------

class DataProcessor:
    """Runs the full analytics pipeline on loaded store, sales and warehouse tables."""

    def __init__(self, thresholds=None):
        # None -> data-driven tiers (terciles); a dict -> absolute configurable thresholds.
        self.thresholds = copy.deepcopy(thresholds) if thresholds is not None else None
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # -- loading -----------------------------------------------------------

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # -- integration and cleansing ----------------------------------------

    def data_integration(self):
        """Join, filter, clean and deduplicate the loaded tables."""
        self._check_loaded()

        stores = self.store_df.reindex(columns=[
            "store_key", "store_id", "brand_name", "org_path",
            "private_domain_type", "a_value_type", "opening_date",
        ])
        stores["brand_name"] = stores["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND_NAME)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")
        stores = stores[
            stores["a_value_type"].isin(HIGH_VALUE_TYPES)
            & stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        ]

        warehouses = self.warehouse_df.reindex(columns=["biz_id", "git_repo"])
        warehouses = warehouses.drop_duplicates(subset=["biz_id"], keep="first")

        sales = self.sales_df.reindex(columns=[
            "trans_date", "store_key", "store_id", "amount", "biz_id",
        ]).copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]
        sales = sales.drop(columns=["store_id"])

        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged[merged["trans_date"] >= merged["opening_date"]]
        merged = merged.merge(warehouses, on="biz_id", how="inner")

        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return merged.reset_index(drop=True)

    # -- helpers -----------------------------------------------------------

    @staticmethod
    def _prepare_sales(df):
        if df is None:
            df = pd.DataFrame()
        data = df.reindex(columns=["store_id", "trans_date", "amount"]).copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        return data

    # -- RFM ---------------------------------------------------------------

    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (avg monthly
        transactions), monetary (avg monthly amount)."""
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = data.groupby("store_id").agg(
            first=("trans_date", "min"),
            last=("trans_date", "max"),
            cnt=("amount", "size"),
            total=("amount", "sum"),
        ).reset_index()
        months = np.maximum((agg["last"] - agg["first"]).dt.days / 30.0, 1.0)
        agg["recency"] = (now - agg["last"]).dt.days.clip(lower=0).astype(int)
        agg["frequency"] = agg["cnt"].astype(float) / months
        agg["monetary"] = agg["total"].astype(float) / months
        return agg[RFM_COLUMNS].reset_index(drop=True)

    # -- STL decomposition -------------------------------------------------

    def time_series_decomposition(self, df):
        """One row per store with the last trend, seasonal and residual values
        of the STL decomposition of the monthly transaction amount series."""
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.groupby(group["trans_date"].dt.to_period("M"))["amount"]
                .sum()
                .sort_index()
            )
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index).astype(float).interpolate(limit_direction="both")
            values = series.to_numpy(dtype=float)
            trend, seasonal, residual = decompose_series(values)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # -- value tags --------------------------------------------------------

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary value with the STL trend level into value_tag.
        trend / monetary >= 1.1 -> Growth High Value,
        trend / monetary <= 0.9 -> Potential High Value,
        otherwise Stable High Value."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        rfm_part = rfm_df.reindex(columns=["store_id", "monetary"])
        decomp_part = (
            decomp_df.reindex(columns=["store_id", "trend"])
            if decomp_df is not None and not decomp_df.empty
            else pd.DataFrame(columns=["store_id", "trend"])
        )
        merged = rfm_part.merge(decomp_part, on="store_id", how="left")

        monetary = pd.to_numeric(merged["monetary"], errors="coerce").to_numpy(dtype=float)
        trend = pd.to_numeric(merged["trend"], errors="coerce").to_numpy(dtype=float)
        valid = (monetary > 0) & np.isfinite(trend) & np.isfinite(monetary)
        safe_monetary = np.where(monetary > 0, monetary, 1.0)
        ratio = np.where(valid, trend / safe_monetary, 1.0)

        tags = np.select(
            [valid & (ratio >= GROWTH_RATIO), valid & (ratio <= POTENTIAL_RATIO)],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({
            "store_id": merged["store_id"].values,
            "value_tag": tags,
        }, columns=TAG_COLUMNS)

    # -- RFM segmentation --------------------------------------------------

    @staticmethod
    def _tercile_scores(values, higher_is_better):
        """Score 1-3 by data-driven terciles. 3 = best tier."""
        s = pd.Series(values, dtype=float)
        pct = s.rank(ascending=higher_is_better, method="average", pct=True).to_numpy(dtype=float)
        return np.where(pct > 2.0 / 3.0, 3, np.where(pct > 1.0 / 3.0, 2, 1))

    def _absolute_scores(self, recency_weeks, frequency, monetary):
        rt = self.thresholds["recency_weeks"]
        ft = self.thresholds["frequency"]
        mt = self.thresholds["monetary"]
        r_score = np.where(recency_weeks <= rt[3], 3, np.where(recency_weeks <= rt[2], 2, 1))
        f_score = np.where(frequency >= ft[3], 3, np.where(frequency >= ft[2], 2, 1))
        m_score = np.where(monetary >= mt[3], 3, np.where(monetary >= mt[2], 2, 1))
        return r_score, f_score, m_score

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3, 3 = best) and segment."""
        df = rfm_df.copy() if rfm_df is not None else pd.DataFrame(columns=RFM_COLUMNS)
        for col in RFM_COLUMNS:
            if col not in df.columns:
                df[col] = pd.Series(dtype=float)
        if df.empty:
            df["R_score"] = pd.Series(dtype=int)
            df["F_score"] = pd.Series(dtype=int)
            df["M_score"] = pd.Series(dtype=int)
            df["segment"] = pd.Series(dtype=object)
            return df

        recency_days = pd.to_numeric(df["recency"], errors="coerce").to_numpy(dtype=float)
        recency_weeks = recency_days / 7.0
        frequency = pd.to_numeric(df["frequency"], errors="coerce").to_numpy(dtype=float)
        monetary = pd.to_numeric(df["monetary"], errors="coerce").to_numpy(dtype=float)

        if self.thresholds is None:
            # Lower recency is better, so higher_is_better=False for recency.
            r_score = self._tercile_scores(recency_days, higher_is_better=False)
            f_score = self._tercile_scores(frequency, higher_is_better=True)
            m_score = self._tercile_scores(monetary, higher_is_better=True)
        else:
            r_score, f_score, m_score = self._absolute_scores(recency_weeks, frequency, monetary)

        df["R_score"] = np.asarray(r_score).astype(int)
        df["F_score"] = np.asarray(f_score).astype(int)
        df["M_score"] = np.asarray(m_score).astype(int)
        df["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        return df.reset_index(drop=True)

    def segment_statistics(self, df):
        """Store count proportion and amount contribution proportion per segment."""
        if df is None or df.empty or "segment" not in df.columns:
            return pd.DataFrame(columns=STATS_COLUMNS)

        total_stores = df["store_id"].nunique()
        total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())
        rows = []
        for seg in SEGMENT_TYPES:
            sub = df[df["segment"] == seg]
            store_count = int(sub["store_id"].nunique()) if not sub.empty else 0
            seg_amount = float(pd.to_numeric(sub["amount"], errors="coerce").sum()) if not sub.empty else 0.0
            rows.append({
                "segment_type": seg,
                "store_count": store_count,
                "store_count_proportion": store_count / total_stores if total_stores else 0.0,
                "amount_contribution_proportion": seg_amount / total_amount if total_amount else 0.0,
            })
        return pd.DataFrame(rows, columns=STATS_COLUMNS)

    # -- whole pipeline ----------------------------------------------------

    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=RESULT_COLUMNS)

        rfm_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_info = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = df.merge(store_info, on="store_id", how="inner")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return result.reset_index(drop=True)
