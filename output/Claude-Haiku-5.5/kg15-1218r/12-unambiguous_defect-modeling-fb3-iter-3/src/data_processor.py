"""Data integration, cleansing, feature engineering, RFM segmentation and STL analysis."""

import copy
import math
from datetime import datetime

import numpy as np
import pandas as pd

RELEVANT_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat"]
HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_GIT_REPO = "UNKNOWN_REPO"
DETAIL_LINK_PREFIX = "git://"

# Industry-style RFM thresholds (configurable).
# recency: days since last transaction, lower is better.
# frequency: average monthly transaction count, higher is better.
# monetary: average monthly transaction amount, higher is better.
RFM_THRESHOLDS = {
    "recency": {"high": 90.0, "low": 180.0},
    "frequency": {"high": 1.0, "low": 0.3},
    "monetary": {"high": 1000.0, "low": 300.0},
}

# Key: (R is high, F is high, M is high), score 3 counts as high.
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

# Value tag thresholds: ratio of STL trend level to average monthly amount.
TREND_GROWTH_RATIO = 1.05
TREND_DECLINE_RATIO = 0.95

STL_PERIOD = 12
STL_MIN_OBS = 2 * STL_PERIOD
STL_SEASONAL_SPAN = 7
STL_INNER_ITERATIONS = 2

PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "trans_date",
    "amount",
    "biz_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]

_THRESHOLD_ALIASES = {
    "r": "recency",
    "recency": "recency",
    "f": "frequency",
    "frequency": "frequency",
    "m": "monetary",
    "monetary": "monetary",
}


# ---------------------------------------------------------------------- #
# Numerical helpers (LOESS / STL implemented with numpy only)
# ---------------------------------------------------------------------- #
def _next_odd(value: float) -> int:
    value = int(math.ceil(value))
    return value if value % 2 == 1 else value + 1


def _loess_eval(x, y, x_eval, span):
    """Local weighted linear regression (tricube weights) evaluated at x_eval."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    x_eval = np.asarray(x_eval, dtype=float)
    out = np.zeros(len(x_eval))
    n = len(x)
    if n == 0:
        return out
    if n == 1:
        out[:] = y[0]
        return out

    k = min(n, max(2, int(span)))
    for j, e in enumerate(x_eval):
        dist = np.abs(x - e)
        idx = np.argsort(dist, kind="stable")[:k]
        h = dist[idx].max() * 1.001 + 1e-9
        w = (1.0 - (dist[idx] / h) ** 3) ** 3
        xs = x[idx] - e
        ys = y[idx]
        sw = w.sum()
        mx = (w * xs).sum() / sw
        my = (w * ys).sum() / sw
        vx = (w * (xs - mx) ** 2).sum()
        if vx < 1e-12:
            out[j] = my
        else:
            slope = (w * (xs - mx) * (ys - my)).sum() / vx
            out[j] = my - slope * mx
    return out


def _moving_average(values, window):
    values = np.asarray(values, dtype=float)
    return np.convolve(values, np.ones(window) / window, mode="valid")


def _cycle_subseries(detrended, period):
    """Smooth each cycle-subseries and extend it by one period on both sides."""
    n = len(detrended)
    positions = np.arange(-period, n + period)
    out = np.zeros(n + 2 * period)
    for r in range(period):
        idx = np.arange(r, n, period)
        if idx.size == 0:
            continue
        eval_pos = positions[np.mod(positions, period) == r]
        est = _loess_eval(
            idx.astype(float),
            detrended[idx],
            eval_pos.astype(float),
            STL_SEASONAL_SPAN,
        )
        out[eval_pos + period] = est
    return out


def _stl_decompose(values, period=STL_PERIOD):
    """Simplified STL decomposition. Returns (trend, seasonal, residual) arrays."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty.copy(), empty.copy()

    x = np.arange(n, dtype=float)
    if n < STL_MIN_OBS:
        # Not enough observations for a seasonal cycle: local trend only.
        trend = _loess_eval(x, y, x, min(n, STL_SEASONAL_SPAN))
        seasonal = np.zeros(n)
        residual = y - trend
        return trend, seasonal, residual

    trend_span = _next_odd(1.5 * period / (1.0 - 1.5 / STL_SEASONAL_SPAN))
    low_span = _next_odd(period)

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(STL_INNER_ITERATIONS):
        detrended = y - trend
        cycle = _cycle_subseries(detrended, period)
        low = _moving_average(cycle, period)
        low = _moving_average(low, period)
        low = _moving_average(low, 3)
        low = _loess_eval(x, low, x, low_span)
        seasonal = cycle[period:period + n] - low
        trend = _loess_eval(x, y - seasonal, x, trend_span)

    residual = y - trend - seasonal
    return trend, seasonal, residual


def _normalize_thresholds(raw):
    """Merge user-supplied RFM thresholds with the defaults.

    Accepted layouts:
      * dict keyed by dimension (recency/frequency/monetary or R/F/M), value dict with
        high/low or high_threshold/low_threshold, or a (high, low) pair
      * list of records with dimension, high_threshold, low_threshold
    """
    base = copy.deepcopy(RFM_THRESHOLDS)
    if not raw:
        return base

    if isinstance(raw, dict):
        items = list(raw.items())
    else:
        items = []
        for item in raw:
            if isinstance(item, dict):
                items.append((item.get("dimension"), item))
            else:
                items.append((getattr(item, "dimension", None), item))

    for dim, val in items:
        name = _THRESHOLD_ALIASES.get(str(dim).strip().lower()) if dim is not None else None
        if name is None:
            continue
        if isinstance(val, dict):
            high = val.get("high", val.get("high_threshold"))
            low = val.get("low", val.get("low_threshold"))
        elif isinstance(val, (tuple, list)) and len(val) == 2:
            high, low = val
        else:
            high = getattr(val, "high_threshold", None)
            low = getattr(val, "low_threshold", None)
        if high is not None:
            base[name]["high"] = float(high)
        if low is not None:
            base[name]["low"] = float(low)
    return base


class DataProcessor:
    """Runs the full analytics pipeline on loaded store, sales and warehouse tables."""

    def __init__(self, relevant_domain_types=None, rfm_thresholds=None):
        self.relevant_domain_types = list(relevant_domain_types or RELEVANT_DOMAIN_TYPES)
        self.thresholds = _normalize_thresholds(rfm_thresholds)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    @staticmethod
    def _prepare_sales(df):
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data

    @staticmethod
    def _normalize_keys(df, columns):
        """Trim and stringify join/key columns so that equal keys always match."""
        data = df.copy()
        for col in columns:
            if col in data.columns:
                data[col] = data[col].astype(str).str.strip()
        return data

    @staticmethod
    def _build_detail_links(df):
        """Repository URI referring to the warehouse, the store and the transaction date."""
        date_str = pd.to_datetime(df["trans_date"]).dt.strftime("%Y-%m-%d")
        return (
            DETAIL_LINK_PREFIX
            + df["git_repo"].astype(str)
            + "/stores/"
            + df["store_id"].astype(str)
            + "/"
            + date_str
        )

    # ------------------------------------------------------------------ #
    # Integration, cleansing and deduplication
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Clean, deduplicate, join and filter the loaded tables, keeping all their columns."""
        self._check_loaded()

        # Store dimension: fill missing brand names, keep high-value relevant stores.
        stores = self._normalize_keys(self.store_df, ["store_key", "store_id"])
        brand = stores["brand_name"].where(stores["brand_name"].notna(), "").astype(str).str.strip()
        stores["brand_name"] = brand
        stores.loc[stores["brand_name"] == "", "brand_name"] = DEFAULT_BRAND_NAME
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores["private_domain_type"] = stores["private_domain_type"].astype(str).str.strip()
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(self.relevant_domain_types))
        ]
        stores = stores.rename(columns={"store_id": "dim_store_id"})
        store_cols = [
            "store_key",
            "dim_store_id",
            "brand_name",
            "org_path",
            "private_domain_type",
            "a_value_type",
            "opening_date",
        ]
        stores = stores[store_cols].drop_duplicates("store_key")

        # Sales detail: remove NULL amounts and abnormal records.
        sales = self._normalize_keys(self._prepare_sales(self.sales_df), ["store_key", "store_id", "biz_id"])
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]

        # Deduplicate on biz_id + trans_date + store_id, keep the latest (first after desc sort).
        sales = sales.sort_values("trans_date", ascending=False)
        sales = sales.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Join sales with stores via store_key.
        df = sales.merge(stores, on="store_key", how="inner")

        # Store identifier comes from the store dimension (authoritative), falling back to sales.
        df["store_id"] = df["dim_store_id"].where(df["dim_store_id"].notna(), df["store_id"])
        df = df.drop(columns=["dim_store_id"])

        # Remove transactions earlier than the store opening date.
        df = df[df["trans_date"] >= df["opening_date"]]

        # Join with warehouse information via biz_id.
        warehouse = self._normalize_keys(self.warehouse_df, ["biz_id"])[["biz_id", "git_repo"]]
        warehouse = warehouse.drop_duplicates("biz_id")
        df = df.merge(warehouse, on="biz_id", how="left")
        df["git_repo"] = df["git_repo"].fillna(DEFAULT_GIT_REPO)

        df = df.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        df["detail_link"] = self._build_detail_links(df) if not df.empty else pd.Series(dtype=object)
        return df

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (monthly count), monetary (monthly amount)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = self._prepare_sales(df).dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now())
        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        )

        months = np.maximum((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0, 1.0)
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "store_id": grouped.index,
                "recency": recency.astype(int).to_numpy(),
                "frequency": (grouped["tx_count"] / months).to_numpy(dtype=float),
                "monetary": (grouped["total_amount"] / months).to_numpy(dtype=float),
            },
            columns=columns,
        )
        return result

    # ------------------------------------------------------------------ #
    # STL time-series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """One row per store: latest STL trend, seasonal and residual of the monthly amount series."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = self._prepare_sales(df).dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        data["month"] = data["trans_date"].dt.to_period("M")
        monthly = data.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level="store_id"):
            series = series.droplevel("store_id").sort_index()
            full_index = pd.period_range(series.index.min(), series.index.max(), freq="M")
            series = series.reindex(full_index, fill_value=0.0)
            trend, seasonal, residual = _stl_decompose(series.to_numpy(dtype=float))
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from STL trend level versus monthly amount."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan
        base["trend"] = base["trend"].fillna(base["monetary"])

        monetary = base["monetary"].astype(float).replace(0.0, np.nan)
        ratio = (base["trend"].astype(float) / monetary).fillna(1.0).to_numpy()

        tags = np.select(
            [ratio >= TREND_GROWTH_RATIO, ratio >= TREND_DECLINE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags}, columns=columns)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        result = rfm_df.copy()
        if result.empty:
            for col in ["R_score", "F_score", "M_score"]:
                result[col] = pd.Series(dtype=int)
            result["segment"] = pd.Series(dtype=object)
            return result

        rec = pd.to_numeric(result["recency"], errors="coerce").astype(float)
        freq = pd.to_numeric(result["frequency"], errors="coerce").astype(float)
        mon = pd.to_numeric(result["monetary"], errors="coerce").astype(float)

        r_cfg = self.thresholds["recency"]
        f_cfg = self.thresholds["frequency"]
        m_cfg = self.thresholds["monetary"]

        # Recency: lower is better. Score 3 = recent (high), 1 = stale (low), 2 = medium.
        result["R_score"] = np.select(
            [rec <= r_cfg["high"], rec > r_cfg["low"]], [3, 1], default=2
        ).astype(int)
        # Frequency and monetary: higher is better.
        result["F_score"] = np.select(
            [freq >= f_cfg["high"], freq < f_cfg["low"]], [3, 1], default=2
        ).astype(int)
        result["M_score"] = np.select(
            [mon >= m_cfg["high"], mon < m_cfg["low"]], [3, 1], default=2
        ).astype(int)

        result["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(result["R_score"], result["F_score"], result["M_score"])
        ]
        return result

    # ------------------------------------------------------------------ #
    # Segment statistics
    # ------------------------------------------------------------------ #
    def segment_statistics(self, df):
        """Store-count and amount-contribution proportions per segment type."""
        columns = [
            "segment",
            "store_count",
            "store_count_proportion",
            "amount_total",
            "amount_contribution_proportion",
        ]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        stores = df.drop_duplicates("store_id")
        counts = stores["segment"].value_counts()
        amounts = df.groupby("segment")["amount"].sum().reindex(counts.index, fill_value=0.0)

        total_stores = float(counts.sum())
        total_amount = float(amounts.sum())
        result = pd.DataFrame(
            {
                "segment": counts.index,
                "store_count": counts.to_numpy(),
                "store_count_proportion": counts.to_numpy() / total_stores,
                "amount_total": amounts.to_numpy(dtype=float),
                "amount_contribution_proportion": (
                    amounts.to_numpy(dtype=float) / total_amount if total_amount > 0 else 0.0
                ),
            },
            columns=columns,
        )
        return result

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = self._build_detail_links(result)

        result = result.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        return result
