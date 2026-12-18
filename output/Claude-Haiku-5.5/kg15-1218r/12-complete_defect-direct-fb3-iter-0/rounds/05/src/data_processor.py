"""Data cleansing, integration, feature engineering, RFM segmentation and pipeline."""

import numpy as np
import pandas as pd
from datetime import datetime


HIGH_VALUE_LABEL = "High Value"
DEFAULT_BRAND = "Unknown Brand"
DETAIL_URL_TEMPLATE = (
    "https://ops.example.com/high-value-stores/{store_id}/details"
    "?biz_id={biz_id}&trans_date={trans_date}"
)

# Configurable RFM thresholds: (upper/better tier bound, middle tier bound)
RFM_THRESHOLDS = {
    # recency in days: <= first -> 3 (best), <= second -> 2, else 1
    "recency_days": (30, 90),
    # frequency in average monthly transactions: >= first -> 3, >= second -> 2, else 1
    "frequency": (0.5, 0.3),
    # monetary in average monthly transaction amount: >= first -> 3, >= second -> 2, else 1
    "monetary": (800.0, 400.0),
}

# Value tag rules
VALUE_TAG_RULES = {
    "growth_recency_days": 90,
    "stable_recency_days": 180,
    "growth_trend_ratio": 1.0,
}

STL_PERIOD = 12

# Key: (R is high, F is high, M is high); high means score 3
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

PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Runs integration, cleansing, feature engineering and segmentation."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.rfm_thresholds = {k: tuple(v) for k, v in RFM_THRESHOLDS.items()}

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        for name, df in (
            ("store_df", store_df),
            ("sales_df", sales_df),
            ("warehouse_df", warehouse_df),
        ):
            if not isinstance(df, pd.DataFrame):
                raise TypeError(f"{name} must be a pandas DataFrame")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data not loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    # Multi-table integration (join + High Value filter only)
    # ------------------------------------------------------------------
    def data_integration(self):
        """Join store, sales and warehouse tables and keep only high-value stores."""
        self._require_loaded()

        # Store dimension: fill empty brand names, parse opening dates, keep high value
        stores = self.store_df.copy()
        brand = stores["brand_name"].astype("object")
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.where(~blank, DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        high_mask = stores["a_value_type"].astype(str).str.strip() == HIGH_VALUE_LABEL
        stores = stores[high_mask]

        # Sales detail: store_id always comes from the store dimension via store_key
        sales = self.sales_df.copy()
        sales = sales.drop(columns=[c for c in ["store_id"] if c in sales.columns])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")

        # Join sales with high-value stores via store_key
        joined = sales.merge(stores, on="store_key", how="inner")

        # Join with warehouse info via biz_id
        wh = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        wh = wh.drop(columns=[c for c in wh.columns if c in joined.columns and c != "biz_id"])
        joined = joined.merge(wh, on="biz_id", how="inner")

        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Data cleansing and deduplication
    # ------------------------------------------------------------------
    def clean_data(self, df):
        """Remove NULL amounts, abnormal transactions and duplicate records."""
        if df is None or df.empty:
            return df.copy() if df is not None else pd.DataFrame()
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")

        # Missing values: remove NULL amounts (and unreadable dates)
        data = data.dropna(subset=["amount", "trans_date"])
        # Outliers: amount <= 0, or transaction before store opening date
        data = data[data["amount"] > 0]
        data = data[data["trans_date"] >= data["opening_date"]]

        # Deduplicate on biz_id + trans_date + store_id, keep latest (trans_date desc first row)
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return data.reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    @staticmethod
    def _prepare_series_frame(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        return data

    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        empty = pd.DataFrame(columns=["store_id", "recency", "frequency", "monetary"])
        if df is None or df.empty:
            return empty
        data = self._prepare_series_frame(df)
        if data.empty:
            return empty

        now = pd.Timestamp(datetime.now())
        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        agg["frequency"] = agg["tx_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[["store_id", "recency", "frequency", "monetary"]].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Time series decomposition
    # ------------------------------------------------------------------
    @staticmethod
    def _stl_decompose(y, periods):
        """Lightweight STL-style decomposition (moving-average trend,
        seasonal means by calendar month or position, remainder residual)."""
        n = len(y)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty
        if n < 4:
            trend = np.full(n, float(np.mean(y)))
            seasonal = np.zeros(n)
            return trend, seasonal, y - trend

        window = STL_PERIOD if n >= 2 * STL_PERIOD else max(3, n // 2)
        window = min(window, n)
        trend = (
            pd.Series(y)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        detrended = y - trend

        if n >= 2 * STL_PERIOD:
            keys = np.asarray(periods.month)
        else:
            keys = np.arange(n) % max(2, n // 2)

        seasonal_raw = (
            pd.Series(detrended).groupby(keys).transform("mean").to_numpy()
        )
        seasonal = seasonal_raw - seasonal_raw.mean()
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """Return one row per store: store_id, trend, seasonal, residual (latest values)."""
        out_cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=out_cols)
        data = self._prepare_series_frame(df)
        if data.empty:
            return pd.DataFrame(columns=out_cols)

        rows = []
        for store_id, g in data.groupby("store_id"):
            monthly = (
                g.groupby(g["trans_date"].dt.to_period("M"))["amount"]
                .mean()
                .sort_index()
            )
            full_idx = pd.period_range(
                monthly.index.min(), monthly.index.max(), freq="M"
            )
            monthly = monthly.reindex(full_idx).interpolate(limit_direction="both")
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(y, full_idx)
            rows.append(
                (store_id, float(trend[-1]), float(seasonal[-1]), float(residual[-1]))
            )
        return pd.DataFrame(rows, columns=out_cols)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store: store_id, value_tag."""
        out_cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=out_cols)

        merged = rfm_df[["store_id", "recency", "frequency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty and "trend" in decomp_df.columns:
            merged = merged.merge(
                decomp_df[["store_id", "trend"]], on="store_id", how="left"
            )
        else:
            merged["trend"] = 0.0
        merged["trend"] = merged["trend"].fillna(0.0)

        # Average transaction amount = monetary / frequency (same unit as STL trend)
        avg_ticket = merged["monetary"] / merged["frequency"].replace(0, np.nan)
        trend_ratio = (merged["trend"] / avg_ticket).replace([np.inf, -np.inf], np.nan)
        trend_ratio = trend_ratio.fillna(0.0)

        growing = (
            (merged["recency"] <= VALUE_TAG_RULES["growth_recency_days"])
            & (trend_ratio >= VALUE_TAG_RULES["growth_trend_ratio"])
        )
        stable = merged["recency"] <= VALUE_TAG_RULES["stable_recency_days"]
        tags = np.where(
            growing,
            "Growth High Value",
            np.where(stable, "Stable High Value", "Potential High Value"),
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        result = rfm_df.copy()
        thr = self.rfm_thresholds

        rec = result["recency"].to_numpy(dtype=float)
        freq = result["frequency"].to_numpy(dtype=float)
        mon = result["monetary"].to_numpy(dtype=float)

        r_a, r_b = thr["recency_days"]
        f_a, f_b = thr["frequency"]
        m_a, m_b = thr["monetary"]

        r_score = np.where(rec <= r_a, 3, np.where(rec <= r_b, 2, 1)).astype(int)
        f_score = np.where(freq >= f_a, 3, np.where(freq >= f_b, 2, 1)).astype(int)
        m_score = np.where(mon >= m_a, 3, np.where(mon >= m_b, 2, 1)).astype(int)

        result["R_score"] = r_score
        result["F_score"] = f_score
        result["M_score"] = m_score
        result["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return result

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        joined = self.data_integration()
        data = self.clean_data(joined)
        out_columns = list(data.columns) + PROCESSED_EXTRA_COLUMNS
        if data.empty:
            return pd.DataFrame(columns=out_columns)

        src = data[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(src)
        decomp = self.time_series_decomposition(src)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = data.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            DETAIL_URL_TEMPLATE.format(
                store_id=sid,
                biz_id=bid,
                trans_date=pd.Timestamp(d).strftime("%Y-%m-%d"),
            )
            for sid, bid, d in zip(
                result["store_id"],
                result["biz_id"],
                result["trans_date"],
            )
        ]
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        result = result.reset_index(drop=True)
        return result[out_columns]
