"""Data integration, cleansing, RFM metrics, STL decomposition, segmentation and pipeline."""

import math
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
TARGET_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"

# Configurable industry thresholds for RFM tiering.
# Score 3 = best tier (recent / frequent / high-spending).
RFM_THRESHOLDS = {
    "recency_weeks": {3: 4.0, 2: 12.0},        # weeks since last txn: <=4 -> 3, <=12 -> 2, else 1
    "frequency_per_month": {3: 1.0, 2: 0.5},   # avg monthly transactions: >=1 -> 3, >=0.5 -> 2, else 1
    "monetary": None,                           # None -> data-driven tiers
    "monetary_quantiles": {3: 0.67, 2: 0.33},  # used when monetary is None
}

# Key: R_high * 4 + F_high * 2 + M_high * 1
SEGMENT_BY_CODE = {
    7: "High-Value Customer",
    3: "Important Retention Customer",
    5: "Important Development Customer",
    1: "Important Recovery Customer",
    6: "General Value Customer",
    2: "General Retained Customer",
    4: "General Development Customer",
    0: "General New Customer",
}

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
VALUE_TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


# ---------------------------------------------------------------------------
# Numerical helpers (LOESS / STL implemented with numpy only)
# ---------------------------------------------------------------------------

def _odd(value):
    value = int(math.ceil(value))
    return value if value % 2 == 1 else value + 1


def _loess(y, span):
    """Local linear LOESS smoothing over an equally spaced series with tricube weights."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 3:
        return y.copy()
    half = max(1, int(max(span, 3)) // 2)
    h = half + 1.0
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        xs = x[lo:hi]
        ys = y[lo:hi]
        d = np.abs(xs - i) / h
        w = np.clip(1.0 - d ** 3, 0.0, None) ** 3
        sw = w.sum()
        if sw <= 0:
            out[i] = ys.mean()
            continue
        mx = (w * xs).sum() / sw
        my = (w * ys).sum() / sw
        sxx = (w * (xs - mx) ** 2).sum()
        if sxx < 1e-12:
            out[i] = my
        else:
            b = (w * (xs - mx) * (ys - my)).sum() / sxx
            out[i] = my + b * (i - mx)
    return out


def _moving_average(x, window):
    return np.convolve(x, np.ones(window) / window, mode="valid")


def _stl_decompose(y, period, n_inner=2, seasonal_span=7):
    """Simplified STL decomposition. Returns (trend, seasonal, residual) arrays."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    p = int(period)
    trend_span = _odd(1.5 * p / (1.0 - 1.5 / seasonal_span))

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(n_inner):
        detrended = y - trend
        cycle = np.zeros(n + 2 * p)
        filled = np.zeros(n + 2 * p, dtype=bool)
        for k in range(p):
            sub = detrended[k::p]
            if len(sub) == 0:
                continue
            smooth = _loess(sub, seasonal_span)
            vals = np.concatenate(([smooth[0]], smooth, [smooth[-1]]))
            pos = k + p * np.arange(len(vals))
            mask = pos < len(cycle)
            cycle[pos[mask]] = vals[mask]
            filled[pos[mask]] = True
        cycle = pd.Series(np.where(filled, cycle, np.nan)).ffill().bfill().to_numpy()

        low = _moving_average(cycle, p)
        low = _moving_average(low, p)
        low = _moving_average(low, 3)  # length n
        seasonal = cycle[p:p + n] - low
        trend = _loess(y - seasonal, trend_span)

    residual = y - trend - seasonal
    return trend, seasonal, residual


# ---------------------------------------------------------------------------
# Main processor
# ---------------------------------------------------------------------------

class DataProcessor:
    """Runs integration, cleansing, feature engineering and segmentation on loaded tables."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.processed_df = None

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data has not been loaded. Call load_data() first.")

    # -- integration --------------------------------------------------------

    def data_integration(self):
        """Join store, sales and warehouse tables and apply conditional filters."""
        self._require_loaded()

        store = self.store_df.copy()
        store["brand_name"] = store["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        mask = store["a_value_type"].isin(HIGH_VALUE_TYPES) & store[
            "private_domain_type"
        ].isin(TARGET_PRIVATE_DOMAIN_TYPES)
        store = store[mask].copy()

        sales = self.sales_df.copy()
        if "store_id" in sales.columns:
            sales = sales.drop(columns=["store_id"])  # store dimension is the authoritative source
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"]).copy()

        joined = sales.merge(store, on="store_key", how="inner")
        joined = joined.merge(warehouse, on="biz_id", how="inner")
        return joined.reset_index(drop=True)

    def _cleanse(self, df):
        """Remove NULL/invalid amounts, pre-opening transactions and duplicates."""
        if df.empty:
            return df.copy()
        cleaned = df.copy()
        cleaned = cleaned[cleaned["amount"].notna()]
        cleaned = cleaned[cleaned["amount"] > 0]
        cleaned = cleaned[cleaned["trans_date"].notna()]
        cleaned = cleaned[cleaned["trans_date"] >= cleaned["opening_date"]]
        cleaned = cleaned.sort_values("trans_date", ascending=False, kind="mergesort")
        cleaned = cleaned.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        cleaned = cleaned.sort_values(["trans_date", "store_id"]).reset_index(drop=True)
        return cleaned

    # -- RFM ----------------------------------------------------------------

    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency (avg monthly txns), monetary (avg monthly amount)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        work = df[["store_id", "trans_date", "amount"]].copy()
        work["trans_date"] = pd.to_datetime(work["trans_date"], errors="coerce")
        work["amount"] = pd.to_numeric(work["amount"], errors="coerce")
        work = work.dropna(subset=["trans_date"])
        if work.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        grouped = (
            work.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now())
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0)
        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency.astype(int),
                "frequency": grouped["txn_count"] / months,
                "monetary": grouped["total_amount"] / months,
            },
            columns=RFM_COLUMNS,
        )
        return result.reset_index(drop=True)

    # -- time series --------------------------------------------------------

    def time_series_decomposition(self, df):
        """STL decomposition of each store's monthly transaction amount."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        work = df[["store_id", "trans_date", "amount"]].copy()
        work["trans_date"] = pd.to_datetime(work["trans_date"], errors="coerce")
        work["amount"] = pd.to_numeric(work["amount"], errors="coerce")
        work = work.dropna(subset=["trans_date"])

        rows = []
        for store_id, group in work.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            )
            y = monthly.to_numpy(dtype=float)
            n = len(y)
            if n == 0:
                continue

            if n == 1:
                trend = y.copy()
                seasonal = np.zeros(n)
                residual = np.zeros(n)
            elif n < 6:
                trend = _loess(y, 3)
                seasonal = np.zeros(n)
                residual = y - trend
            else:
                period = 12 if n >= 24 else n // 2
                trend, seasonal, residual = _stl_decompose(y, period)

            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1] - trend[0]),  # net trend change over the period
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )

        if not rows:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # -- value tags ---------------------------------------------------------

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM metrics and STL trend into a value_tag per store."""
        if rfm_df is None or decomp_df is None or rfm_df.empty or decomp_df.empty:
            return pd.DataFrame(columns=VALUE_TAG_COLUMNS)

        merged = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=VALUE_TAG_COLUMNS)

        trend = merged["trend"].to_numpy(dtype=float)
        recency = merged["recency"].to_numpy(dtype=float)
        monetary = merged["monetary"].to_numpy(dtype=float)

        conditions = [
            trend > 0,
            (recency <= 90) & (trend >= -0.05 * np.abs(monetary)),
        ]
        choices = ["Growth High Value", "Stable High Value"]
        tags = np.select(conditions, choices, default="Potential High Value")

        return pd.DataFrame(
            {"store_id": merged["store_id"].values, "value_tag": tags},
            columns=VALUE_TAG_COLUMNS,
        )

    # -- RFM segmentation ---------------------------------------------------

    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers (1-3) and assign one of 8 segment types."""
        df = rfm_df.copy() if rfm_df is not None else pd.DataFrame(columns=RFM_COLUMNS)
        extra = ["R_score", "F_score", "M_score", "segment"]
        if df.empty:
            for col in extra:
                df[col] = pd.Series(dtype=object if col == "segment" else int)
            return df

        recency_weeks = df["recency"].to_numpy(dtype=float) / 7.0
        frequency = df["frequency"].to_numpy(dtype=float)
        monetary = df["monetary"].to_numpy(dtype=float)

        r_t = RFM_THRESHOLDS["recency_weeks"]
        f_t = RFM_THRESHOLDS["frequency_per_month"]
        m_t = RFM_THRESHOLDS["monetary"]
        if m_t is None:
            q = RFM_THRESHOLDS["monetary_quantiles"]
            m_t = {
                3: float(np.quantile(monetary, q[3])),
                2: float(np.quantile(monetary, q[2])),
            }

        r_score = np.where(recency_weeks <= r_t[3], 3, np.where(recency_weeks <= r_t[2], 2, 1))
        f_score = np.where(frequency >= f_t[3], 3, np.where(frequency >= f_t[2], 2, 1))
        m_score = np.where(monetary >= m_t[3], 3, np.where(monetary >= m_t[2], 2, 1))

        code = (r_score == 3).astype(int) * 4 + (f_score == 3).astype(int) * 2 + (m_score == 3).astype(int)
        segments = [SEGMENT_BY_CODE[int(c)] for c in code]

        df["R_score"] = r_score.astype(int)
        df["F_score"] = f_score.astype(int)
        df["M_score"] = m_score.astype(int)
        df["segment"] = segments
        return df.reset_index(drop=True)

    # -- pipeline -----------------------------------------------------------

    def process_all(self):
        """Run the whole pipeline; returns one row per cleansed transaction."""
        integrated = self.data_integration()
        cleaned = self._cleanse(integrated)

        output_columns = list(cleaned.columns) + [
            c for c in PROCESSED_EXTRA_COLUMNS if c not in cleaned.columns
        ]
        if cleaned.empty:
            self.processed_df = pd.DataFrame(columns=output_columns)
            return self.processed_df

        metric_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        rfm_seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm_seg, decomp)

        store_info = rfm_seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="inner"
        )

        result = cleaned.merge(store_info, on="store_id", how="inner")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self.processed_df = result
        return result

    # -- statistics & filtering ---------------------------------------------

    def segment_statistics(self, df=None):
        """Store count and transaction amount proportions per segment type."""
        source = self.processed_df if df is None else df
        columns = ["segment", "store_count", "store_ratio", "total_amount", "amount_ratio"]
        if source is None or source.empty:
            return pd.DataFrame(columns=columns)

        stores = source.drop_duplicates(subset=["store_id"])[["store_id", "segment"]]
        store_counts = stores.groupby("segment").size()
        amounts = source.groupby("segment")["amount"].sum()

        stats = pd.DataFrame({"store_count": store_counts, "total_amount": amounts}).fillna(0)
        total_stores = stats["store_count"].sum()
        total_amount = stats["total_amount"].sum()
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = stats["total_amount"] / total_amount if total_amount else 0.0
        stats = stats.sort_values("store_count", ascending=False).reset_index()
        return stats[columns]

    def filter_by_segment(self, segment, df=None):
        """Return rows whose segment equals the given type (case-insensitive)."""
        source = self.processed_df if df is None else df
        if source is None or source.empty:
            return pd.DataFrame()
        target = str(segment).strip().lower()
        mask = source["segment"].astype(str).str.lower() == target
        return source[mask].reset_index(drop=True)
