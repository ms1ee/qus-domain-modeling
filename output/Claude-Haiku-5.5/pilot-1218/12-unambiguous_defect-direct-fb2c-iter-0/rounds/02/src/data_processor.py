"""Data integration, cleansing, feature engineering, RFM segmentation and STL decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd


STORE_REQUIRED = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]


def _loess_smooth(y, window):
    """Local linear LOESS smoother with tricube weights (index as x-axis)."""
    n = len(y)
    x = np.arange(n, dtype=float)
    window = int(min(max(window, 3), n))
    out = np.empty(n, dtype=float)
    for i in range(n):
        dist = np.abs(x - i)
        idx = np.argsort(dist, kind="stable")[:window]
        h = dist[idx].max()
        if h <= 0:
            out[i] = y[i]
            continue
        u = dist[idx] / h
        w = np.clip(1.0 - u ** 3, 0.0, None) ** 3
        total = w.sum()
        if total <= 0:
            out[i] = y[i]
            continue
        xs = x[idx]
        ys = y[idx]
        xm = np.sum(w * xs) / total
        ym = np.sum(w * ys) / total
        sxx = np.sum(w * (xs - xm) ** 2)
        if sxx < 1e-12:
            out[i] = ym
        else:
            slope = np.sum(w * (xs - xm) * (ys - ym)) / sxx
            out[i] = ym + slope * (i - xm)
    return out


def _seasonal_component(detrended, period):
    """Cycle-subseries mean seasonal estimate, centred to zero mean."""
    n = len(detrended)
    seasonal = np.zeros(n, dtype=float)
    for k in range(period):
        idx = np.arange(k, n, period)
        if len(idx) > 0:
            seasonal[idx] = detrended[idx].mean()
    seasonal -= seasonal.mean()
    return seasonal


def _stl_decompose(y, period=12):
    """Simplified STL (inner loop of LOESS trend + cycle-subseries seasonal).

    Returns (trend, seasonal, residual) arrays with the same length as y.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 3:
        return y.copy(), np.zeros(n), np.zeros(n)
    p = period if n >= 2 * period else 1
    window = max(3, int(round(0.5 * n)))
    trend = y.copy()
    seasonal = np.zeros(n, dtype=float)
    for _ in range(2):
        if p > 1:
            seasonal = _seasonal_component(y - trend, p)
        else:
            seasonal = np.zeros(n, dtype=float)
        trend = _loess_smooth(y - seasonal, window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full analytics pipeline on loaded store, sales and warehouse tables."""

    RELEVANT_PRIVATE_DOMAIN_TYPES = ["Enterprise WeChat", "Mini Program", "Community Group"]
    HIGH_VALUE_LABEL = "High Value"
    DEFAULT_BRAND = "Unknown Brand"
    # Recency thresholds in days: <=low -> score 3, <=high -> score 2, else 1.
    RECENCY_THRESHOLDS = (90, 180)
    TREND_THRESHOLD = 0.05
    STL_PERIOD = 12
    TIER_HIGH = 2.0 / 3.0
    TIER_LOW = 1.0 / 3.0
    # Key: (R is high, F is high, M is high) with high meaning score 3.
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
    RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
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
        "R_score",
        "F_score",
        "M_score",
        "segment",
        "value_tag",
        "detail_link",
    ]

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._processed_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    @staticmethod
    def _check_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} is None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} is missing columns: {missing}")

    def load_data(self, store_df, sales_df, warehouse_df):
        self._check_columns(store_df, STORE_REQUIRED, "store_df")
        self._check_columns(sales_df, SALES_REQUIRED, "sales_df")
        self._check_columns(warehouse_df, WAREHOUSE_REQUIRED, "warehouse_df")

        store = store_df.copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        sales = sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        warehouse = warehouse_df.copy()

        self._store_df = store
        self._sales_df = sales
        self._warehouse_df = warehouse
        self._processed_df = None

    def data_integration(self):
        """Join store <-> sales (store_key) and sales <-> warehouse (biz_id), then filter
        to high-value stores with relevant private domain types."""
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded; call load_data first")

        merged = self._store_df.merge(self._sales_df, on="store_key", how="inner")
        merged = merged.merge(self._warehouse_df, on="biz_id", how="inner")

        value_type = merged["a_value_type"].astype(str).str.strip()
        mask = (value_type == self.HIGH_VALUE_LABEL) & merged["private_domain_type"].isin(
            self.RELEVANT_PRIVATE_DOMAIN_TYPES
        )
        return merged.loc[mask].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Cleansing
    # ------------------------------------------------------------------
    def _cleanse(self, df):
        if df is None or df.empty:
            return df.copy() if df is not None else pd.DataFrame()
        out = df.copy()

        # Missing brand names
        brand = out["brand_name"]
        valid_brand = brand.notna() & (brand.astype(str).str.strip() != "")
        out["brand_name"] = brand.where(valid_brand, self.DEFAULT_BRAND)

        # Missing / outlier amounts and dates before store opening
        out["trans_date"] = pd.to_datetime(out["trans_date"], errors="coerce")
        out["opening_date"] = pd.to_datetime(out["opening_date"], errors="coerce")
        mask = (
            out["amount"].notna()
            & (out["amount"] > 0)
            & out["trans_date"].notna()
            & (out["trans_date"] >= out["opening_date"])
        )
        out = out.loc[mask]

        # Deduplication on composite key, keeping the latest transaction record
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        out = out.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return out

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (transactions per month),
        monetary (average amount per month)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(int)

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.values,
                "frequency": (grouped["tx_count"] / months).values,
                "monetary": (grouped["total_amount"] / months).values,
            }
        )

    # ------------------------------------------------------------------
    # STL time-series decomposition
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual.

        The store's average monthly transaction amount is decomposed with a simplified STL.
        Output values are dimensionless (normalised by the store's mean monthly amount):
          trend    = (last trend value - first trend value) / mean level  (relative trend change)
          seasonal = (max - min of seasonal component) / mean level      (seasonal amplitude)
          residual = std of residual component / mean level              (irregularity)
        """
        result_cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=result_cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=result_cols)

        monthly = (
            data.groupby(["store_id", pd.Grouper(key="trans_date", freq="MS")])["amount"]
            .mean()
            .reset_index()
        )

        rows = []
        for store_id, grp in monthly.groupby("store_id"):
            series = grp.set_index("trans_date")["amount"].sort_index()
            full_index = pd.date_range(series.index.min(), series.index.max(), freq="MS")
            series = series.reindex(full_index).interpolate(limit_direction="both")
            y = series.to_numpy(dtype=float)

            trend, seasonal, _ = _stl_decompose(y, period=self.STL_PERIOD)
            residual = y - trend - seasonal
            level = max(float(np.mean(np.abs(y))), 1e-9)

            trend_change = (trend[-1] - trend[0]) / level if len(y) > 1 else 0.0
            seasonal_amp = (seasonal.max() - seasonal.min()) / level
            residual_std = float(np.std(residual)) / level

            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend_change),
                    "seasonal": float(seasonal_amp),
                    "residual": float(residual_std),
                }
            )
        return pd.DataFrame(rows, columns=result_cols)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store: store_id, value_tag.

        - "Growth High Value": STL trend change above +TREND_THRESHOLD
        - "Potential High Value": trend declining below -TREND_THRESHOLD, or store lapsed
          (recency beyond the second recency threshold)
        - "Stable High Value": otherwise
        """
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "recency"]].drop_duplicates("store_id").reset_index(drop=True)
        if decomp_df is not None and not decomp_df.empty:
            merged = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            merged = base.assign(trend=0.0)

        trend = merged["trend"].fillna(0.0).astype(float)
        lapsed = merged["recency"].astype(float) > self.RECENCY_THRESHOLDS[1]
        merged["value_tag"] = np.select(
            [trend > self.TREND_THRESHOLD, (trend < -self.TREND_THRESHOLD) | lapsed],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return merged[cols]

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def _tier_score(self, series):
        pct = series.astype(float).rank(method="average", pct=True)
        return np.where(
            pct > self.TIER_HIGH,
            3,
            np.where(pct > self.TIER_LOW, 2, 1),
        ).astype(int)

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        columns = self.RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        out = rfm_df[self.RFM_COLUMNS].copy().reset_index(drop=True)
        low, high = self.RECENCY_THRESHOLDS
        rec = out["recency"].astype(float).to_numpy()
        out["R_score"] = np.where(rec <= low, 3, np.where(rec <= high, 2, 1)).astype(int)
        out["F_score"] = self._tier_score(out["frequency"])
        out["M_score"] = self._tier_score(out["monetary"])

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (bool(r == 3), bool(f == 3), bool(m == 3))
            segments.append(self.SEGMENT_MAP[key])
        out["segment"] = segments
        return out[columns]

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def _build_detail_links(self, df):
        dates = df["trans_date"].dt.strftime("%Y-%m-%d")
        return (
            "repo://"
            + df["git_repo"].astype(str)
            + "/detail?store_id="
            + df["store_id"].astype(str)
            + "&date="
            + dates
        )

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        cleaned = self._cleanse(integrated)

        if cleaned.empty:
            self._processed_df = pd.DataFrame(columns=self.PROCESSED_COLUMNS)
            return self._processed_df.copy()

        metric_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_info = seg.merge(tags, on="store_id", how="left")
        result = cleaned.merge(store_info, on="store_id", how="left")
        result["value_tag"] = result["value_tag"].fillna("Stable High Value")
        result["detail_link"] = self._build_detail_links(result)
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

        self._processed_df = result
        return result.copy()
