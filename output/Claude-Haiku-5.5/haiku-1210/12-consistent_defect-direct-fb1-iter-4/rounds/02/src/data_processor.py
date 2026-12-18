"""Data integration, cleansing, RFM analysis, STL decomposition and segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPES = ["High", "High Value"]
KEPT_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
UNKNOWN_REPO = "Unknown Repo"

BASE_COLUMNS = [
    "store_key",
    "trans_date",
    "amount",
    "biz_id",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "git_repo",
]

PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]

# Default industry-style thresholds.
#   recency_weeks: (score-3 upper bound in weeks, score-2 upper bound in weeks)
#   frequency:     (score-3 lower bound in avg monthly transactions, score-2 lower bound)
#   monetary:      (score-3 lower bound, score-2 lower bound) or None -> data quantiles
DEFAULT_RFM_THRESHOLDS = {
    "recency_weeks": (4, 12),
    "frequency": (4, 2),
    "monetary": None,
}

MONETARY_HIGH_Q = 0.67
MONETARY_MID_Q = 0.33

# Keys are (R is high, F is high, M is high).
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

VALUE_TAG_GROWTH = "Growth High Value"
VALUE_TAG_STABLE = "Stable High Value"
VALUE_TAG_POTENTIAL = "Potential High Value"


class DataProcessor:
    """Runs the full cleansing and analytics pipeline on the loaded tables."""

    def __init__(self, rfm_thresholds=None):
        self.store_df = pd.DataFrame()
        self.sales_df = pd.DataFrame()
        self.warehouse_df = pd.DataFrame()
        self.rfm_thresholds = dict(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)
        self.processed_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    def _prepare_store(self):
        store = self.store_df.copy()
        if store.empty:
            return store
        if "brand_name" not in store.columns:
            store["brand_name"] = np.nan
        store["brand_name"] = store["brand_name"].fillna("Unknown Brand")
        store.loc[store["brand_name"].astype(str).str.strip() == "", "brand_name"] = "Unknown Brand"
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[store["a_value_type"].isin(HIGH_VALUE_TYPES)]
        store = store[store["private_domain_type"].isin(KEPT_DOMAIN_TYPES)]
        return store.drop_duplicates(subset=["store_key"])

    def _prepare_sales(self):
        sales = self.sales_df.copy()
        if sales.empty:
            return sales
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["trans_date", "amount", "store_key", "biz_id"])
        return sales

    def _prepare_warehouse(self):
        wh = self.warehouse_df.copy()
        if wh.empty:
            return wh
        wh = wh.dropna(subset=["biz_id"]).drop_duplicates(subset=["biz_id"])
        return wh

    def data_integration(self):
        """Join, filter and deduplicate the loaded tables. Returns one row per transaction."""
        store = self._prepare_store()
        sales = self._prepare_sales()
        warehouse = self._prepare_warehouse()

        if store.empty or sales.empty:
            return pd.DataFrame(columns=BASE_COLUMNS)

        # Link store dimension and sales detail via store_key.
        joined = sales.merge(store, on="store_key", how="inner")

        # Outlier filtering: non-positive amounts or transactions before opening.
        joined = joined[joined["amount"] > 0]
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Deduplication on biz_id + trans_date + store_id, keeping the latest record.
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Link sales with warehouse information via biz_id (left join keeps all sales rows).
        if warehouse.empty:
            joined["git_repo"] = UNKNOWN_REPO
        else:
            joined = joined.merge(warehouse, on="biz_id", how="left")
            joined["git_repo"] = joined["git_repo"].fillna(UNKNOWN_REPO)

        if joined.empty:
            return pd.DataFrame(columns=BASE_COLUMNS)

        joined = joined.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        return joined

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Return one row per store with recency (days), frequency and monetary."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        now = datetime.now()
        rows = []
        for store_id, g in data.groupby("store_id"):
            first = g["trans_date"].min()
            last = g["trans_date"].max()
            recency = max((now - last.to_pydatetime()).days, 0)
            months = max((last - first).days / 30.0, 1.0)
            frequency = len(g) / months
            monetary = float(g["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": int(recency),
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )

        return pd.DataFrame(rows, columns=cols)

    # ------------------------------------------------------------------
    # STL time series decomposition (numpy/pandas implementation)
    # ------------------------------------------------------------------
    @staticmethod
    def _loess_1d(values, window):
        """Local weighted linear smoothing over the index positions (tricube weights)."""
        y = np.asarray(values, dtype=float)
        n = len(y)
        if n <= 2:
            return y.copy()
        q = int(min(max(int(window), 3), n))
        half = q // 2
        xs_all = np.arange(n, dtype=float)
        out = np.empty(n)
        for i in range(n):
            lo = min(max(i - half, 0), n - q)
            hi = lo + q
            xs = xs_all[lo:hi]
            ys = y[lo:hi]
            d = np.abs(xs - i)
            scale = d.max() + 1.0
            w = (1.0 - (d / scale) ** 3) ** 3
            sw = np.sqrt(w)
            design = np.column_stack([np.ones(q), xs - i])
            beta, *_ = np.linalg.lstsq(design * sw[:, None], ys * sw, rcond=None)
            out[i] = beta[0]
        return out

    @classmethod
    def _stl_decompose(cls, y, period=12):
        """Simplified STL: inner loop of cycle-subseries smoothing and loess trend."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty
        if n < 4:
            trend = y.copy()
            seasonal = np.zeros(n)
            return trend, seasonal, y - trend - seasonal

        p = min(period, n // 2)
        if p < 2:
            trend = cls._loess_1d(y, min(n, 7))
            seasonal = np.zeros(n)
            return trend, seasonal, y - trend - seasonal

        trend_len = int(np.ceil(1.5 * p))
        if trend_len % 2 == 0:
            trend_len += 1
        trend_len = max(3, min(trend_len, n))

        trend = np.zeros(n)
        seasonal = np.zeros(n)
        for _ in range(2):
            detrended = y - trend
            cycle = np.empty(n)
            for k in range(p):
                idx = np.arange(k, n, p)
                cycle[idx] = cls._loess_1d(detrended[idx], 7)
            low = pd.Series(cycle).rolling(p, center=True, min_periods=1).mean()
            low = low.rolling(p, center=True, min_periods=1).mean()
            low = low.rolling(3, center=True, min_periods=1).mean().to_numpy()
            seasonal = cycle - low
            trend = cls._loess_1d(y - seasonal, trend_len)

        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """Return one row per store with the latest trend, seasonal and residual values.

        The decomposed series is the monthly transaction amount total (the same
        basis as the monetary metric), with months without transactions set to 0.
        """
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, g in data.groupby("store_id"):
            monthly = g.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            if monthly.empty:
                continue
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(y, period=12)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """Label each store by comparing STL trend level with average monthly monetary value."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or decomp_df is None or rfm_df.empty or decomp_df.empty:
            return pd.DataFrame(columns=cols)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=cols)

        monetary = merged["monetary"].astype(float).to_numpy()
        trend = merged["trend"].astype(float).to_numpy()
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(monetary > 0, trend / monetary, 1.0)
        ratio = np.where(np.isfinite(ratio), ratio, 1.0)

        tags = np.select(
            [ratio >= 1.05, ratio >= 0.95],
            [VALUE_TAG_GROWTH, VALUE_TAG_STABLE],
            default=VALUE_TAG_POTENTIAL,
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-type segment column."""
        cols = ["store_id", "recency", "frequency", "monetary", "R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        out = rfm_df.copy().reset_index(drop=True)
        weeks = out["recency"].astype(float).to_numpy() / 7.0
        freq = out["frequency"].astype(float).to_numpy()
        mon = out["monetary"].astype(float).to_numpy()

        r_hi, r_mid = self.rfm_thresholds["recency_weeks"]
        f_hi, f_mid = self.rfm_thresholds["frequency"]
        m_thr = self.rfm_thresholds.get("monetary")
        if m_thr is None:
            m_hi = float(np.quantile(mon, MONETARY_HIGH_Q))
            m_mid = float(np.quantile(mon, MONETARY_MID_Q))
        else:
            m_hi, m_mid = m_thr

        out["R_score"] = np.where(weeks <= r_hi, 3, np.where(weeks <= r_mid, 2, 1)).astype(int)
        out["F_score"] = np.where(freq >= f_hi, 3, np.where(freq >= f_mid, 2, 1)).astype(int)
        out["M_score"] = np.where(mon >= m_hi, 3, np.where(mon >= m_mid, 2, 1)).astype(int)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (int(r) == 3, int(f) == 3, int(m) == 3)
            segments.append(SEGMENT_MAP[key])
        out["segment"] = segments
        return out[cols]

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the complete pipeline and return one row per transaction."""
        out_cols = BASE_COLUMNS + PROCESSED_EXTRA_COLUMNS
        base = self.data_integration()
        if base.empty:
            self.processed_df = pd.DataFrame(columns=out_cols)
            return self.processed_df

        base = base.copy()
        base["trans_date"] = pd.to_datetime(base["trans_date"])

        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_info = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="inner"
        )
        result = base.merge(store_info, on="store_id", how="inner")

        date_strings = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], date_strings)
        ]

        result = result.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        result = result[out_cols]
        self.processed_df = result
        return result
