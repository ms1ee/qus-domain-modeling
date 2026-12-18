"""Data integration, cleansing, RFM / STL feature engineering and segmentation."""

import math
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
STL_PERIOD = 12
DETAIL_URL_TEMPLATE = (
    "https://analytics.example.com/store-details"
    "?store_id={store_id}&store_key={store_key}&biz_id={biz_id}&trans_date={trans_date}"
)

# Configurable industry thresholds: (high_bound, medium_bound).
# Score 3 (high) if value is within the high bound, 2 (medium) within the medium bound, else 1.
# Recency: lower is better (days since last transaction).
RFM_THRESHOLDS = {
    "recency_days": (90, 180),
    "frequency": (4.0, 2.0),
    "monetary": (5000.0, 1500.0),
}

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
SEGMENT_ORDER = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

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
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _to_float_series(values):
    """Convert a Series of numbers / Decimals / numeric strings / None to float64."""

    def conv(x):
        if x is None:
            return np.nan
        if isinstance(x, (bool, np.bool_)):
            return float(x)
        if isinstance(x, Decimal):
            try:
                return float(x)
            except (InvalidOperation, ValueError):
                return np.nan
        try:
            return float(x)
        except (TypeError, ValueError):
            try:
                return float(str(x).replace(",", "").strip())
            except (TypeError, ValueError):
                return np.nan

    if isinstance(values, pd.Series):
        converted = [conv(v) for v in values.tolist()]
        return pd.Series(converted, index=values.index, dtype=float)
    return pd.Series([conv(v) for v in values], dtype=float)


def _is_missing_brand(value):
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        pass
    return str(value).strip() == ""


def _loess(x, y, frac):
    """Local linear LOESS smoother with tricube weights (numpy only)."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    n = y.size
    if n == 0:
        return np.array([], dtype=float)
    if n == 1:
        return y.copy()
    k = int(min(n, max(2, math.ceil(frac * n))))
    out = np.empty(n, dtype=float)
    for i in range(n):
        d = np.abs(x - x[i])
        h = np.partition(d, k - 1)[k - 1]
        if h <= 0:
            w = (d <= 0).astype(float)
        else:
            u = d / h
            w = np.where(u < 1.0, (1.0 - u ** 3) ** 3, 0.0)
        s0 = w.sum()
        if s0 <= 0:
            out[i] = y[i]
            continue
        dx = x - x[i]
        s1 = (w * dx).sum()
        s2 = (w * dx * dx).sum()
        t0 = (w * y).sum()
        t1 = (w * dx * y).sum()
        denom = s0 * s2 - s1 * s1
        if abs(denom) > 1e-12 * max(1.0, s0 * s2):
            out[i] = (s2 * t0 - s1 * t1) / denom
        else:
            out[i] = t0 / s0
    return out


def _stl_decompose(y):
    """Simplified STL decomposition (inner loop, numpy-only).

    Returns (trend, seasonal, residual) arrays of the same length as y.
    """
    y = np.asarray(y, dtype=float)
    n = y.size
    if n == 0:
        empty = np.array([], dtype=float)
        return empty, empty.copy(), empty.copy()
    if n < 4:
        trend = np.full(n, y.mean())
        seasonal = np.zeros(n)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    period = max(2, min(STL_PERIOD, n // 2))
    x = np.arange(n, dtype=float)
    trend_frac = min(1.0, max(0.3, 1.5 * period / n))
    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(2):
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            if idx.size == 0:
                continue
            cycle[idx] = _loess(idx.astype(float), detrended[idx], frac=1.0)
        low = _loess(x, cycle, frac=trend_frac)
        seasonal = cycle - low
        trend = _loess(x, y - seasonal, frac=trend_frac)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full cleansing, feature engineering and segmentation pipeline."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._integrated = None
        self._processed = None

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
        self._integrated = None
        self._processed = None

    # ------------------------------------------------------- cleansing helpers
    def _clean_stores(self):
        df = self._store_df.copy()
        df["brand_name"] = [
            DEFAULT_BRAND if _is_missing_brand(v) else v
            for v in df["brand_name"].tolist()
        ]
        df["opening_date"] = pd.to_datetime(df["opening_date"], errors="coerce")
        mask = df["a_value_type"].astype(str).str.strip() == HIGH_VALUE_TYPE
        return df[mask.values]

    @staticmethod
    def _deduplicate(df):
        if df.empty:
            return df
        ordered = df.sort_values("trans_date", ascending=False, kind="mergesort")
        deduped = ordered.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        return deduped.reset_index(drop=True)

    @staticmethod
    def _cleanse_transactions(df):
        """Remove NULL amounts, non-positive amounts, and transactions earlier
        than the store opening date; then deduplicate."""
        if df.empty:
            return df
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")
        data["amount"] = _to_float_series(data["amount"])
        data = data.dropna(subset=["amount", "trans_date"])
        data = data[data["amount"] > 0]
        data = data[data["trans_date"] >= data["opening_date"]]
        return DataProcessor._deduplicate(data)

    # ------------------------------------------------------------ integration
    def data_integration(self):
        """Join and filter the loaded tables (high-value stores only).

        Links store dimension and sales detail via store_key, and sales detail
        with warehouse information via biz_id.
        """
        if self._store_df is None:
            raise RuntimeError("No data loaded. Call load_data first.")

        stores = self._clean_stores()
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = _to_float_series(sales["amount"])

        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged.merge(self._warehouse_df, on="biz_id", how="inner")
        self._integrated = merged.reset_index(drop=True)
        return self._integrated.copy()

    # ----------------------------------------------------------- feature prep
    @staticmethod
    def _prepare(df, columns):
        data = df[columns].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = _to_float_series(data["amount"])
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        return data

    # ------------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)
        data = self._prepare(df, ["store_id", "trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now())
        rows = []
        for store_id, g in data.groupby("store_id", sort=True):
            first = g["trans_date"].min()
            last = g["trans_date"].max()
            months = max(1.0, (last - first).days / 30.0)
            recency = max(0, int((now - last).days))
            frequency = float(len(g)) / months
            monetary = float(g["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": frequency,
                    "monetary": monetary,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------ STL decomposition
    def time_series_decomposition(self, df):
        """Per store: trend (change over the period), seasonal (std of seasonal
        component), residual (std of residual component) of the monthly average
        transaction amount series."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)
        data = self._prepare(df, ["store_id", "trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        rows = []
        for store_id, g in data.groupby("store_id", sort=True):
            series = g.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").mean().interpolate(limit_direction="both")
            values = monthly.to_numpy(dtype=float)
            values = values[np.isfinite(values)]
            if values.size == 0:
                values = np.zeros(1)
            trend, seasonal, residual = _stl_decompose(values)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1] - trend[0]),
                    "seasonal": float(np.std(seasonal)),
                    "residual": float(np.std(residual)),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        columns = ["store_id", "value_tag"]
        if rfm_df is None or decomp_df is None or len(rfm_df) == 0 or len(decomp_df) == 0:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=columns)

        recent_days = RFM_THRESHOLDS["recency_days"][0]
        median_monetary = float(rfm_df["monetary"].median())
        is_recent = merged["recency"] <= recent_days
        growing = merged["trend"] > 0
        conditions = [
            growing & is_recent,
            is_recent | (merged["monetary"] >= median_monetary),
        ]
        merged["value_tag"] = np.select(
            conditions,
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[columns].reset_index(drop=True)

    # ----------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        if rfm_df is None or len(rfm_df) == 0:
            base = rfm_df.copy() if rfm_df is not None else pd.DataFrame(
                columns=["store_id", "recency", "frequency", "monetary"]
            )
            for col in ["R_score", "F_score", "M_score", "segment"]:
                base[col] = pd.Series(dtype=object if col == "segment" else int)
            return base

        df = rfm_df.copy()
        r_hi, r_mid = RFM_THRESHOLDS["recency_days"]
        f_hi, f_mid = RFM_THRESHOLDS["frequency"]
        m_hi, m_mid = RFM_THRESHOLDS["monetary"]

        rec = pd.to_numeric(df["recency"], errors="coerce").to_numpy(dtype=float)
        freq = pd.to_numeric(df["frequency"], errors="coerce").to_numpy(dtype=float)
        mon = pd.to_numeric(df["monetary"], errors="coerce").to_numpy(dtype=float)

        r_score = np.where(rec <= r_hi, 3, np.where(rec <= r_mid, 2, 1))
        f_score = np.where(freq >= f_hi, 3, np.where(freq >= f_mid, 2, 1))
        m_score = np.where(mon >= m_hi, 3, np.where(mon >= m_mid, 2, 1))

        keys = list(
            zip(
                (r_score == 3).tolist(),
                (f_score == 3).tolist(),
                (m_score == 3).tolist(),
            )
        )
        df["R_score"] = r_score.astype(int)
        df["F_score"] = f_score.astype(int)
        df["M_score"] = m_score.astype(int)
        df["segment"] = [SEGMENT_MAP[k] for k in keys]
        return df.reset_index(drop=True)

    # --------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self._cleanse_transactions(self.data_integration())
        if integrated.empty:
            self._processed = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self._processed.copy()

        metrics_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(
            rfm[["store_id", "recency", "frequency", "monetary"]], on="store_id", how="left"
        )
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            DETAIL_URL_TEMPLATE.format(
                store_id=quote(str(s), safe=""),
                store_key=quote(str(k), safe=""),
                biz_id=quote(str(b), safe=""),
                trans_date=quote(str(d), safe=""),
            )
            for s, k, b, d in zip(
                result["store_id"], result["store_key"], result["biz_id"], date_str
            )
        ]

        result = result[PROCESSED_COLUMNS].reset_index(drop=True)
        self._processed = result
        return result.copy()

    # ------------------------------------------------------------- statistics
    def segment_statistics(self, df=None):
        """Store-count and amount-contribution proportions per segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        source = self._processed if df is None else df
        if source is None or len(source) == 0:
            return pd.DataFrame(columns=columns)

        total_stores = source["store_id"].nunique()
        total_amount = float(pd.to_numeric(source["amount"], errors="coerce").sum())
        store_counts = source.groupby("segment")["store_id"].nunique()
        amounts = source.groupby("segment")["amount"].sum()

        stats = pd.DataFrame(
            {
                "store_count": store_counts,
                "amount_total": amounts,
            }
        )
        stats = stats.reindex(SEGMENT_ORDER, fill_value=0)
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = (
            stats["amount_total"] / total_amount if total_amount else 0.0
        )
        stats = stats.rename_axis("segment").reset_index()
        return stats[columns]
