"""Data cleansing, feature engineering, RFM segmentation and value tagging."""

from datetime import datetime
from urllib.parse import quote

import numpy as np
import pandas as pd


RELEVANT_PRIVATE_DOMAIN_TYPES = ["Mini Program", "Enterprise WeChat"]
TARGET_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_GIT_REPO = "unknown-warehouse"
STL_PERIOD = 12

# Configurable industry-style thresholds.
# Recency is in days since last transaction (lower is better).
# Frequency is average monthly transaction count (higher is better).
# Monetary is average monthly transaction amount (higher is better).
RFM_THRESHOLDS = {
    "recency_high_days": 90,
    "recency_mid_days": 180,
    "frequency_high": 4,
    "frequency_mid": 2,
    "monetary_high": 5000,
    "monetary_mid": 1500,
}

# Ratio of STL trend to average monthly amount used for value tags.
VALUE_TAG_THRESHOLDS = {"growth_ratio": 1.1, "stable_ratio": 0.9}

# Keys are (R_high, F_high, M_high) with 1 meaning score 3.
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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]


def _loess_smooth(y, window):
    """Local linear smoothing with tricube weights (LOESS-style) implemented with numpy."""
    n = len(y)
    half = max(window // 2, 1)
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    bandwidth = float(half + 1)
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        xs = x[lo:hi]
        ys = y[lo:hi]
        dist = np.abs(xs - i)
        w = np.clip(1.0 - (dist / bandwidth) ** 3, 0.0, None) ** 3
        total_w = w.sum()
        if total_w <= 0:
            out[i] = y[i]
            continue
        xm = (w * xs).sum() / total_w
        ym = (w * ys).sum() / total_w
        var = (w * (xs - xm) ** 2).sum()
        if var < 1e-12:
            out[i] = ym
        else:
            slope = (w * (xs - xm) * (ys - ym)).sum() / var
            out[i] = ym + slope * (i - xm)
    return out


def _stl_decompose(y):
    """Simplified STL decomposition (LOESS trend + cycle-subseries seasonal).

    Returns (trend, seasonal, residual) arrays with the same length as y.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.array([], dtype=float)
        return empty, empty, empty
    if n < 4:
        trend = y.copy()
        seasonal = np.zeros(n)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    period = STL_PERIOD if n >= 2 * STL_PERIOD else max(2, n // 2)
    trend_window = period if period % 2 == 1 else period + 1
    max_window = n if n % 2 == 1 else n - 1
    trend_window = min(trend_window, max_window)
    if trend_window < 3:
        trend_window = 3

    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(2):
        deseasoned = y - seasonal
        trend = _loess_smooth(deseasoned, trend_window)
        detrended = y - trend
        raw = np.array([detrended[k::period].mean() for k in range(period)])
        raw = raw - raw.mean()
        seasonal = raw[np.arange(n) % period]
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    REQUIRED_STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
    ]
    REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
    REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._integrated = None
        self._processed = None

    # ----------------------------------------------------------- loading
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables (copies are kept internally)."""
        for name, frame, required in (
            ("store_df", store_df, self.REQUIRED_STORE_COLUMNS),
            ("sales_df", sales_df, self.REQUIRED_SALES_COLUMNS),
            ("warehouse_df", warehouse_df, self.REQUIRED_WAREHOUSE_COLUMNS),
        ):
            if frame is None or not isinstance(frame, pd.DataFrame):
                raise ValueError(f"{name} must be a pandas DataFrame")
            missing = [c for c in required if c not in frame.columns]
            if missing:
                raise ValueError(f"{name} is missing columns: {missing}")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()
        self._integrated = None
        self._processed = None

    def _require_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration
    def data_integration(self):
        """Clean, filter, join and deduplicate the loaded tables."""
        self._require_loaded()
        store = self._store_df.copy()
        sales = self._sales_df.copy()
        warehouse = self._warehouse_df.copy()

        # Key normalisation so that store_key joins are type-safe.
        store["store_key"] = pd.to_numeric(store["store_key"], errors="coerce")
        sales["store_key"] = pd.to_numeric(sales["store_key"], errors="coerce")

        # Missing value handling for store dimension.
        store["brand_name"] = store["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND_NAME)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # Conditional filtering: high-value stores with relevant private domain types.
        store_mask = (store["a_value_type"] == TARGET_VALUE_TYPE) & store["private_domain_type"].isin(
            RELEVANT_PRIVATE_DOMAIN_TYPES
        )
        store = store[store_mask]

        # Missing value handling for sales: remove NULL amounts (and unparseable dates).
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key"])

        # Outlier filtering: non-positive amounts.
        sales = sales[sales["amount"] > 0]

        # Join sales with stores via store_key. The store dimension is the
        # authority for store_id, so any store_id carried by sales is replaced.
        if "store_id" in sales.columns:
            sales = sales.drop(columns=["store_id"])
        merged = sales.merge(store, on="store_key", how="inner")

        # Outlier filtering: transactions before store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Deduplication on biz_id + trans_date + store_id, keep first after descending sort.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Join with warehouse information via biz_id.
        warehouse = warehouse.drop_duplicates(subset=["biz_id"], keep="first")[["biz_id", "git_repo"]]
        merged = merged.merge(warehouse, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].replace("", np.nan).fillna(DEFAULT_GIT_REPO)

        merged = merged.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self._integrated = merged
        return merged.copy()

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _prepare_sales(df):
        required = ["store_id", "trans_date", "amount"]
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"input is missing columns: {missing}")
        d = df[required].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        return d

    # ------------------------------------------------------------- metrics
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency and monetary (monthly averages)."""
        d = self._prepare_sales(df)
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        grouped = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        span_months = (grouped["last_date"] - grouped["first_date"]).dt.days / 30.0
        months = np.maximum(span_months.to_numpy(dtype=float), 1.0)
        recency = (pd.Timestamp(datetime.now()) - grouped["last_date"]).dt.days.to_numpy()

        out = pd.DataFrame(
            {
                "store_id": grouped["store_id"].to_numpy(),
                "recency": recency.astype(float),
                "frequency": grouped["tx_count"].to_numpy(dtype=float) / months,
                "monetary": grouped["total_amount"].to_numpy(dtype=float) / months,
            }
        )
        return out[RFM_COLUMNS]

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount."""
        d = self._prepare_sales(df)
        rows = []
        for store_id, grp in d.groupby("store_id"):
            monthly = grp.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(y)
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

    def generate_value_tags(self, rfm_df, decomp_df):
        """Value tags from RFM monetary level and STL trend level.

        ratio = STL trend / average monthly amount:
          ratio >= growth_ratio -> "Growth High Value"
          ratio >= stable_ratio -> "Stable High Value"
          otherwise             -> "Potential High Value"
        """
        if rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_part = decomp_df[["store_id", "trend"]].copy()
        else:
            trend_part = pd.DataFrame(columns=["store_id", "trend"])
        merged = base.merge(trend_part, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(merged["monetary"])

        monetary = merged["monetary"].astype(float)
        trend_val = merged["trend"].astype(float)
        safe_monetary = monetary.where(monetary > 0, np.nan)
        ratio = (trend_val / safe_monetary).fillna(1.0).to_numpy()

        tags = np.select(
            [
                ratio >= VALUE_TAG_THRESHOLDS["growth_ratio"],
                ratio >= VALUE_TAG_THRESHOLDS["stable_ratio"],
            ],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ---------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M in tiers 1-3 (3 = best) and assign one of 8 segments."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        rec = out["recency"].astype(float).to_numpy()
        freq = out["frequency"].astype(float).to_numpy()
        mon = out["monetary"].astype(float).to_numpy()

        r_score = np.select(
            [rec <= RFM_THRESHOLDS["recency_high_days"], rec <= RFM_THRESHOLDS["recency_mid_days"]],
            [3, 2],
            default=1,
        )
        f_score = np.select(
            [freq >= RFM_THRESHOLDS["frequency_high"], freq >= RFM_THRESHOLDS["frequency_mid"]],
            [3, 2],
            default=1,
        )
        m_score = np.select(
            [mon >= RFM_THRESHOLDS["monetary_high"], mon >= RFM_THRESHOLDS["monetary_mid"]],
            [3, 2],
            default=1,
        )

        r_high = (r_score == 3).astype(int)
        f_high = (f_score == 3).astype(int)
        m_high = (m_score == 3).astype(int)
        segments = [
            SEGMENT_NAMES[(int(r), int(f), int(m))] for r, f, m in zip(r_high, f_high, m_high)
        ]

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = segments
        return out

    # ------------------------------------------------------------- pipeline
    @staticmethod
    def _build_detail_link(git_repo, store_id, trans_date):
        """Repository URI referring to warehouse, store and transaction date."""
        repo_part = quote(str(git_repo), safe="")
        store_part = quote(str(store_id), safe="")
        date_part = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
        return f"git://{repo_part}/{store_part}/{date_part}"

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            empty_cols = list(integrated.columns) + [
                "recency",
                "frequency",
                "monetary",
                "segment",
                "value_tag",
                "detail_link",
            ]
            self._processed = pd.DataFrame(columns=empty_cols)
            return self._processed.copy()

        metrics_src = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_src)
        decomp = self.time_series_decomposition(metrics_src)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_level = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )

        result = integrated.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self._build_detail_link(repo, sid, td)
            for repo, sid, td in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        result = result.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self._processed = result
        return result.copy()
