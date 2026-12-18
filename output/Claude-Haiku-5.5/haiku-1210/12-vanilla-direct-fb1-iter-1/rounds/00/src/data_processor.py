"""Data integration, cleansing, feature engineering and RFM segmentation."""

import numpy as np
import pandas as pd
from datetime import datetime

VALID_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
TARGET_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"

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

# key: (R is high, F is high, M is high)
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

REQUIRED_STORE_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path",
    "private_domain_type", "a_value_type", "opening_date",
]
REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

RFM_OUTPUT_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
PROCESSED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "biz_id", "trans_date", "store_key_sales_placeholder",
]


def _loess_1d(y, frac):
    """Locally weighted linear regression (LOESS) with tricube weights."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return y.copy()
    if n < 3:
        return y.copy()
    k = min(n, max(3, int(np.ceil(frac * n))))
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        d = np.abs(x - i)
        idx = np.argsort(d, kind="mergesort")[:k]
        h = d[idx].max() + 1e-6
        w = (1.0 - (d[idx] / h) ** 3) ** 3
        dx = x[idx] - i
        yy = y[idx]
        sw = w.sum()
        if sw <= 0:
            out[i] = y[i]
            continue
        sx = (w * dx).sum()
        sxx = (w * dx * dx).sum()
        sy = (w * yy).sum()
        sxy = (w * dx * yy).sum()
        det = sw * sxx - sx * sx
        if abs(det) < 1e-12:
            out[i] = sy / sw
        else:
            out[i] = (sxx * sy - sx * sxy) / det
    return out


def _moving_average(x, window):
    return pd.Series(x).rolling(window=window, center=True, min_periods=1).mean().to_numpy(dtype=float)


def _stl_decompose(y, period=12, inner_iter=2):
    """Simplified pure-numpy STL decomposition (loess-based).

    Returns (trend, seasonal, residual) arrays of the same length as y.
    Seasonal decomposition is only applied when at least two full periods exist.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return np.zeros(0), np.zeros(0), np.zeros(0)
    if n < 3:
        trend = y.copy()
        seasonal = np.zeros(n)
    elif n < 2 * period:
        trend = _loess_1d(y, 0.75)
        seasonal = np.zeros(n)
    else:
        trend = np.zeros(n)
        seasonal = np.zeros(n)
        for _ in range(inner_iter):
            detrended = y - trend
            cycle = np.empty(n, dtype=float)
            for p in range(period):
                sub = detrended[p::period]
                cycle[p::period] = _loess_1d(sub, 0.75)
            low = _moving_average(cycle, period)
            low = _moving_average(low, period)
            low = _moving_average(low, 3)
            seasonal = cycle - low
            trend = _loess_1d(y - seasonal, 0.5)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full cleansing / feature / segmentation pipeline."""

    # Optional (low, high) cut-offs per RFM dimension. None means quantile-based
    # tiers (terciles) computed from the data. For recency, a lower value is better.
    # Example industry setting: {"recency": (30, 90), "frequency": (2, 4), "monetary": (3000, 8000)}
    RFM_THRESHOLDS = {"recency": None, "frequency": None, "monetary": None}
    STL_PERIOD = 12
    TREND_THRESHOLD = 0.05
    RECENT_DAYS = 90

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.processed_df = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    @staticmethod
    def _check_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} is None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} is missing columns: {missing}")

    def load_data(self, store_df, sales_df, warehouse_df):
        self._check_columns(store_df, REQUIRED_STORE_COLUMNS, "store_df")
        self._check_columns(sales_df, REQUIRED_SALES_COLUMNS, "sales_df")
        self._check_columns(warehouse_df, REQUIRED_WAREHOUSE_COLUMNS, "warehouse_df")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.integrated_df = None
        self.processed_df = None

    # ------------------------------------------------------------------
    # Integration and cleansing
    # ------------------------------------------------------------------
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        # Store dimension: fill missing brand, filter high-value stores
        store = self.store_df.copy()
        store["brand_name"] = store["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[
            (store["a_value_type"] == TARGET_VALUE_TYPE)
            & (store["private_domain_type"].isin(VALID_DOMAIN_TYPES))
        ]
        store = store.drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: remove NULL amounts
        sales = self.sales_df.copy()
        if "store_id" in sales.columns:
            sales = sales.drop(columns=["store_id"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna() & sales["trans_date"].notna()]

        # Join store dimension with sales via store_key
        merged = sales.merge(store, on="store_key", how="inner")

        # Outlier filtering: non-positive amounts and pre-opening transactions
        merged = merged[
            (merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])
        ]

        # Join warehouse information via biz_id
        warehouse = self.warehouse_df[REQUIRED_WAREHOUSE_COLUMNS].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplication on biz_id + trans_date + store_id, keep latest (sorted desc)
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        merged = merged.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        self.integrated_df = merged
        return merged.copy()

    @staticmethod
    def _clean_sales(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"]).reset_index(drop=True)
        return data

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_OUTPUT_COLUMNS)
        data = self._clean_sales(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_OUTPUT_COLUMNS)

        now = pd.Timestamp(datetime.now())
        grouped = data.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            cnt=("amount", "size"),
            total=("amount", "sum"),
        ).reset_index()

        grouped["recency"] = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(int)
        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        grouped["frequency"] = grouped["cnt"] / months
        grouped["monetary"] = grouped["total"] / months

        return grouped[RFM_OUTPUT_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Time-series decomposition
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's average monthly transaction amount.

        Output per store:
          trend    - relative growth of the trend component (last vs first month)
          seasonal - seasonal component value in the latest month
          residual - residual component value in the latest month
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = self._clean_sales(df)
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        rows = []
        for store_id, sub in data.groupby("store_id"):
            periods = sub["trans_date"].dt.to_period("M")
            monthly = sub.groupby(periods)["amount"].mean().sort_index()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            monthly = monthly.reindex(full_index).interpolate(limit_direction="both")
            y = monthly.to_numpy(dtype=float)

            trend, seasonal, residual = _stl_decompose(y, period=self.STL_PERIOD)

            growth = 0.0
            if len(trend) > 1 and abs(trend[0]) > 1e-9:
                growth = float((trend[-1] - trend[0]) / abs(trend[0]))

            rows.append(
                {
                    "store_id": store_id,
                    "trend": growth,
                    "seasonal": float(seasonal[-1]) if len(seasonal) else 0.0,
                    "residual": float(residual[-1]) if len(residual) else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM recency with STL trend to produce value_tag per store."""
        base = rfm_df[["store_id", "recency"]].drop_duplicates(subset=["store_id"])
        if decomp_df is not None and not decomp_df.empty:
            dec = decomp_df[["store_id", "trend"]].drop_duplicates(subset=["store_id"])
        else:
            dec = pd.DataFrame({"store_id": [], "trend": []})
        merged = base.merge(dec, on="store_id", how="left")

        trend = pd.to_numeric(merged["trend"], errors="coerce").fillna(0.0)
        recency = pd.to_numeric(merged["recency"], errors="coerce").fillna(np.inf)
        T = self.TREND_THRESHOLD

        conditions = [
            trend > T,
            (trend >= -T) & (recency <= self.RECENT_DAYS),
        ]
        choices = ["Growth High Value", "Stable High Value"]
        merged["value_tag"] = np.select(conditions, choices, default="Potential High Value")
        return merged[["store_id", "value_tag"]].reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    @staticmethod
    def _tier_scores(values, thresholds, higher_is_better):
        values = pd.to_numeric(pd.Series(values), errors="coerce").fillna(0.0)
        if values.empty:
            return pd.Series([], dtype=int)
        if thresholds is None:
            low = float(values.quantile(1 / 3))
            high = float(values.quantile(2 / 3))
        else:
            low, high = float(thresholds[0]), float(thresholds[1])
        v = values.to_numpy(dtype=float)
        if higher_is_better:
            scores = np.where(v >= high, 3, np.where(v >= low, 2, 1))
        else:
            scores = np.where(v <= low, 3, np.where(v <= high, 2, 1))
        return pd.Series(scores, index=values.index, dtype=int)

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3, 3 = best) and segment columns."""
        df = rfm_df.copy().reset_index(drop=True)
        thresholds = self.RFM_THRESHOLDS or {}
        df["R_score"] = self._tier_scores(df["recency"], thresholds.get("recency"), higher_is_better=False)
        df["F_score"] = self._tier_scores(df["frequency"], thresholds.get("frequency"), higher_is_better=True)
        df["M_score"] = self._tier_scores(df["monetary"], thresholds.get("monetary"), higher_is_better=True)

        segments = []
        for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"]):
            key = (int(r) == 3, int(f) == 3, int(m) == 3)
            segments.append(SEGMENT_MAP[key])
        df["segment"] = segments
        return df

    # ------------------------------------------------------------------
    # Full pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        integrated = self.data_integration()
        output_columns = list(integrated.columns) + [
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
        ]
        if integrated.empty:
            self.processed_df = pd.DataFrame(columns=output_columns)
            return self.processed_df.copy()

        sales_view = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(sales_view)
        decomp = self.time_series_decomposition(sales_view)
        seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(seg, decomp)

        store_info = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = integrated.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        date_strs = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], date_strs)
        ]
        result = result.reset_index(drop=True)
        self.processed_df = result
        return result.copy()

    # ------------------------------------------------------------------
    # Segment statistics and filtering
    # ------------------------------------------------------------------
    def segment_statistics(self, df=None):
        """Store-count and transaction-amount proportions per segment type."""
        src = self.processed_df if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        if src is None or src.empty:
            return pd.DataFrame(columns=columns)

        store_counts = src.groupby("segment")["store_id"].nunique()
        amount_sums = src.groupby("segment")["amount"].sum()
        total_stores = src["store_id"].nunique()
        total_amount = float(src["amount"].sum())

        out = pd.DataFrame({"segment": SEGMENT_NAMES})
        out["store_count"] = out["segment"].map(store_counts).fillna(0).astype(int)
        out["amount_sum"] = out["segment"].map(amount_sums).fillna(0.0).astype(float)
        out["store_ratio"] = (out["store_count"] / total_stores).round(4) if total_stores else 0.0
        out["amount_ratio"] = (out["amount_sum"] / total_amount).round(4) if total_amount else 0.0
        return out[columns]

    def filter_by_segment(self, segment, df=None):
        """Return rows whose segment matches (case-insensitive)."""
        src = self.processed_df if df is None else df
        if src is None or src.empty or segment is None:
            return src.copy() if src is not None else pd.DataFrame()
        target = str(segment).strip().lower()
        mask = src["segment"].astype(str).str.strip().str.lower() == target
        return src[mask].copy()
