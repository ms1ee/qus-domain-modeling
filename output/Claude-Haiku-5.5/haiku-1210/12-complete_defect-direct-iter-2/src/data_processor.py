"""Data integration, cleansing, RFM analysis, STL-style decomposition and labelling."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
DEFAULT_WAREHOUSE = "Unknown"

# Configurable industry thresholds.
# recency_days: score 3 if recency <= first value, score 2 if <= second value, else 1.
# frequency / monetary: score 3 if value >= first value, score 2 if >= second value, else 1.
RFM_THRESHOLDS = {
    "recency_days": (30, 90),
    "frequency": (0.5, 0.2),
    "monetary": (1500.0, 500.0),
}

# Keys: (R is high, F is high, M is high) -> segment name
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

VALUE_TAGS = ("Growth High Value", "Stable High Value", "Potential High Value")

PROCESSED_COLUMNS = [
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
    "sale_id",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _odd(value):
    value = int(max(3, value))
    return value if value % 2 == 1 else value + 1


def _loess_smooth(y, window):
    """Local weighted linear smoother (tricube kernel) evaluated at every point."""
    n = len(y)
    half = window // 2
    out = np.empty(n, dtype=float)
    idx = np.arange(n)
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        xs = (idx[lo:hi] - i).astype(float)
        ys = y[lo:hi]
        h = np.max(np.abs(xs)) + 1.0
        w = (1.0 - (np.abs(xs) / h) ** 3) ** 3
        total_w = w.sum()
        if total_w <= 0:
            out[i] = ys.mean()
            continue
        sx = (w * xs).sum()
        sy = (w * ys).sum()
        sxx = (w * xs * xs).sum()
        sxy = (w * xs * ys).sum()
        den = total_w * sxx - sx * sx
        if abs(den) < 1e-12:
            out[i] = sy / total_w
        else:
            out[i] = (sxx * sy - sx * sxy) / den
    return out


def _stl_last_components(values, period=12, iterations=2):
    """STL-style decomposition (Loess-based). Returns the latest trend, seasonal, residual."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 3:
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
    else:
        use_season = n >= 2 * period
        trend_window = _odd(period + 1) if use_season else _odd(5)
        trend = _loess_smooth(y, trend_window)
        seasonal = np.zeros(n)
        if use_season:
            for _ in range(iterations):
                detrended = y - trend
                cycle = np.array(
                    [detrended[k::period].mean() for k in range(period)]
                )
                cycle = cycle - cycle.mean()
                seasonal = cycle[np.arange(n) % period]
                trend = _loess_smooth(y - seasonal, trend_window)
    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Runs the full cleansing, feature engineering and segmentation pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.rfm_thresholds = copy.deepcopy(RFM_THRESHOLDS)

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        required = {
            "store": (store_df, ["store_key", "store_id", "brand_name", "org_path",
                                 "private_domain_type", "a_value_type", "opening_date"]),
            "sales": (sales_df, ["trans_date", "store_key", "amount", "biz_id"]),
            "warehouse": (warehouse_df, ["biz_id", "git_repo"]),
        }
        for name, (frame, cols) in required.items():
            if frame is None:
                raise ValueError(f"{name} table is None")
            missing = [c for c in cols if c not in frame.columns]
            if missing:
                raise ValueError(f"{name} table missing columns: {missing}")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # -------------------------------------------------------- integration/clean
    def data_integration(self):
        """Cleanse, filter to High Value stores, join all tables and deduplicate."""
        self._check_loaded()

        store = self.store_df.copy()
        sales = self.sales_df.copy()
        wh = self.warehouse_df.copy()

        # Store dimension cleansing
        brand = store["brand_name"].astype(object)
        brand = brand.where(brand.isna() | brand.astype(str).str.strip().ne(""), np.nan)
        store["brand_name"] = brand.fillna(DEFAULT_BRAND)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[store["a_value_type"] == HIGH_VALUE_TYPE]
        store = store.drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail cleansing
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]

        # Warehouse dimension
        wh = wh.drop_duplicates(subset=["biz_id"], keep="first")

        # Joins: store_key (store <-> sales), biz_id (sales <-> warehouse)
        joined = sales.merge(store, on="store_key", how="inner")
        joined = joined[joined["trans_date"] >= joined["opening_date"]]
        joined = joined.merge(wh, on="biz_id", how="left")
        joined["git_repo"] = joined["git_repo"].fillna(DEFAULT_WAREHOUSE)

        # Deduplication on biz_id + trans_date + store_id, keep latest (first after desc sort)
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        return joined.reset_index(drop=True)

    @staticmethod
    def _prepare_sales(df):
        missing = [c for c in ("store_id", "trans_date", "amount") if c not in df.columns]
        if missing:
            raise ValueError(f"input missing columns: {missing}")
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])
        return d

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency and monetary (per average month)."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        d = self._prepare_sales(df)
        if d.empty:
            return pd.DataFrame(columns=cols)

        now = pd.Timestamp(datetime.now())
        grouped = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            trans_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        result = pd.DataFrame({
            "store_id": grouped["store_id"],
            "recency": (now - grouped["last_date"]).dt.days.astype(float),
            "frequency": grouped["trans_count"] / months,
            "monetary": grouped["total_amount"] / months,
        })
        return result[cols].reset_index(drop=True)

    # --------------------------------------------------- time-series decomposition
    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly amounts (latest components)."""
        cols = ["store_id", "trend", "seasonal", "residual"]
        d = self._prepare_sales(df)
        if d.empty:
            return pd.DataFrame(columns=cols)

        rows = []
        for store_id, group in d.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            )
            trend, seasonal, residual = _stl_last_components(monthly.to_numpy(dtype=float))
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=cols)

    # ----------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store by comparing its STL trend level with its average monthly amount."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan

        monetary = base["monetary"].replace(0, np.nan)
        ratio = base["trend"] / monetary
        tags = np.where(
            ratio > 1.05,
            VALUE_TAGS[0],
            np.where(ratio >= 0.95, VALUE_TAGS[1], VALUE_TAGS[2]),
        )
        return pd.DataFrame({"store_id": base["store_id"], "value_tag": tags})[cols].reset_index(drop=True)

    # ---------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 and assign one of 8 segment types."""
        out = rfm_df.copy()
        if out.empty:
            for col in ("R_score", "F_score", "M_score"):
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        t = self.rfm_thresholds
        rec = out["recency"].to_numpy(dtype=float)
        freq = out["frequency"].to_numpy(dtype=float)
        mon = out["monetary"].to_numpy(dtype=float)

        r_hi, r_mid = t["recency_days"]
        f_hi, f_mid = t["frequency"]
        m_hi, m_mid = t["monetary"]

        r_score = np.where(rec <= r_hi, 3, np.where(rec <= r_mid, 2, 1))
        f_score = np.where(freq >= f_hi, 3, np.where(freq >= f_mid, 2, 1))
        m_score = np.where(mon >= m_hi, 3, np.where(mon >= m_mid, 2, 1))

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out

    # ------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        joined = self.data_integration()
        if joined.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        sales_part = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(sales_part)
        decomp = self.time_series_decomposition(sales_part)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_level = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        store_level["value_tag"] = store_level["value_tag"].fillna(VALUE_TAGS[2])

        result = joined.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"https://simulated.local/store-detail?store_id={sid}&trans_date={d}"
            for sid, d in zip(result["store_id"], date_str)
        ]
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return result.reset_index(drop=True)
