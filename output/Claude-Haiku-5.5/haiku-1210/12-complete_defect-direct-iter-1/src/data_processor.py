"""Data integration, cleansing, RFM analysis, STL-style decomposition and
value-tag generation for high-value store operations analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DETAIL_LINK_BASE = "https://simulated.local/store-detail"
TREND_THRESHOLD = 0.02

# Configurable RFM industry thresholds:
#   recency (days since last transaction): <= t1 -> 3, <= t2 -> 2, else 1
#   frequency (avg monthly transactions):   >= t2 -> 3, >= t1 -> 2, else 1
#   monetary (avg monthly amount):          >= t2 -> 3, >= t1 -> 2, else 1
DEFAULT_RFM_THRESHOLDS = {
    "recency": (30, 90),
    "frequency": (2, 4),
    "monetary": (500.0, 2000.0),
}

# (R_score, F_score, M_score) -> segment name
SEGMENT_MAP = {
    (3, 3, 3): "High-Value Customer",
    (1, 3, 3): "Important Retention Customer",
    (3, 1, 3): "Important Development Customer",
    (1, 1, 3): "Important Recovery Customer",
    (3, 3, 1): "General Value Customer",
    (1, 3, 1): "General Retained Customer",
    (3, 1, 1): "General Development Customer",
    (1, 1, 1): "General New Customer",
}
SEGMENT_NAMES = list(SEGMENT_MAP.values())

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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
EXTRA_PROCESS_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


def compute_segment_statistics(df):
    """Store-count and amount-contribution proportions per segment type.

    df: one row per transaction with columns store_id, segment, amount.
    """
    columns = ["segment", "store_count", "store_ratio_pct", "amount_total", "amount_ratio_pct"]
    if df is None or len(df) == 0:
        return pd.DataFrame(columns=columns)

    stores = df.drop_duplicates(subset=["store_id"])
    total_stores = len(stores)
    store_counts = stores["segment"].value_counts()
    amounts = df.groupby("segment")["amount"].sum()
    total_amount = float(df["amount"].sum())

    rows = []
    for seg in SEGMENT_NAMES:
        sc = int(store_counts.get(seg, 0))
        am = float(amounts.get(seg, 0.0))
        rows.append(
            {
                "segment": seg,
                "store_count": sc,
                "store_ratio_pct": round(100.0 * sc / total_stores, 2) if total_stores else 0.0,
                "amount_total": round(am, 2),
                "amount_ratio_pct": round(100.0 * am / total_amount, 2) if total_amount else 0.0,
            }
        )
    return pd.DataFrame(rows, columns=columns)


class DataProcessor:
    """Runs the full cleansing / feature engineering / segmentation pipeline."""

    def __init__(self, rfm_thresholds=None, trend_threshold=TREND_THRESHOLD):
        self.rfm_thresholds = dict(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)
        self.trend_threshold = float(trend_threshold)

        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    @staticmethod
    def _check_columns(df, required, name):
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} is missing required columns: {missing}")

    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables (copies are stored internally)."""
        self._check_columns(store_df, STORE_REQUIRED, "store_df")
        self._check_columns(sales_df, SALES_REQUIRED, "sales_df")
        self._check_columns(warehouse_df, WAREHOUSE_REQUIRED, "warehouse_df")

        store = store_df.copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # store_id comes from the store dimension; drop any duplicate in sales
        sales = sales_df.drop(columns=["store_id"], errors="ignore").copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        self.store_df = store
        self.sales_df = sales
        self.warehouse_df = warehouse_df.copy()
        self.processed_df = None

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Integration + cleansing
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join, filter to high-value stores, cleanse and deduplicate."""
        self._ensure_loaded()

        # Missing values: default brand name
        store = self.store_df.copy()
        brand = store["brand_name"]
        blank = brand.isna() | (brand.astype(str).str.strip() == "")
        store.loc[blank, "brand_name"] = DEFAULT_BRAND_NAME

        # Conditional filter: high-value stores only
        store = store[store["a_value_type"] == HIGH_VALUE_TYPE]

        # Missing values: remove NULL amounts (and unusable dates)
        sales = self.sales_df.dropna(subset=["amount", "trans_date"])

        # Multi-table join: sales <-> store (store_key), sales <-> warehouse (biz_id)
        joined = sales.merge(store, on="store_key", how="inner")
        wh = self.warehouse_df[WAREHOUSE_REQUIRED].drop_duplicates(subset=["biz_id"])
        joined = joined.merge(wh, on="biz_id", how="left")

        # Outliers: non-positive amounts and transactions before store opening
        joined = joined[
            (joined["amount"] > 0) & (joined["trans_date"] >= joined["opening_date"])
        ]

        # Deduplication on (biz_id, trans_date, store_id): keep the first row
        # after sorting trans_date descending (latest record)
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )

        joined = joined.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return joined

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    @staticmethod
    def _prepare_amount_frame(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=RFM_COLUMNS)
        data = self._prepare_amount_frame(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                amount_sum=("amount", "sum"),
            )
            .reset_index()
        )

        span_days = (agg["last_date"] - agg["first_date"]).dt.days.to_numpy(dtype=float)
        months = np.maximum(span_days / 30.0, 1.0)
        recency = (now - agg["last_date"]).dt.days.to_numpy()

        out = pd.DataFrame(
            {
                "store_id": agg["store_id"].to_numpy(),
                "recency": recency.astype(int),
                "frequency": agg["tx_count"].to_numpy(dtype=float) / months,
                "monetary": agg["amount_sum"].to_numpy(dtype=float) / months,
            }
        )
        return out[RFM_COLUMNS]

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's average monthly amount.

        Trend is a centred moving average; seasonal is the calendar-month mean
        of the detrended series (used when at least 24 months exist); residual
        is the remainder. Output per store:
          trend    : relative linear slope of the trend component (per month,
                     normalised by its mean level)
          seasonal : seasonal component of the latest month
          residual : residual component of the latest month
        """
        data = self._prepare_amount_frame(df)
        rows = []
        if data.empty:
            return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

        for store_id, g in data.groupby("store_id"):
            monthly = g.groupby(g["trans_date"].dt.to_period("M"))["amount"].mean().sort_index()
            if monthly.empty:
                continue
            full_idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_idx).astype(float)
            series = series.interpolate(limit_direction="both")
            if series.isna().any():
                series = series.fillna(float(series.mean()) if series.notna().any() else 0.0)

            values = series.to_numpy(dtype=float)
            n = len(values)

            if n >= 24:
                window = 12
            elif n >= 3:
                window = 3
            else:
                window = 1

            trend = (
                pd.Series(values).rolling(window, center=True, min_periods=1).mean().to_numpy()
            )
            detrended = values - trend
            if n >= 24:
                months = np.asarray(full_idx.month)
                seasonal = (
                    pd.Series(detrended).groupby(months).transform("mean").to_numpy(dtype=float)
                )
            else:
                seasonal = np.zeros(n)
            residual = values - trend - seasonal

            slope = float(np.polyfit(np.arange(n), trend, 1)[0]) if n >= 2 else 0.0
            level = float(np.mean(trend))
            trend_rel = slope / abs(level) if abs(level) > 1e-12 else 0.0

            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend_rel),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from the STL trend."""
        base = pd.DataFrame({"store_id": rfm_df["store_id"].to_numpy()})
        if decomp_df is not None and len(decomp_df) > 0:
            merged = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            merged = base.assign(trend=np.nan)

        trend = merged["trend"].fillna(0.0).to_numpy(dtype=float)
        thr = self.trend_threshold
        tags = np.select(
            [trend > thr, trend < -thr],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment."""
        out = rfm_df.copy()
        r_t1, r_t2 = self.rfm_thresholds["recency"]
        f_t1, f_t2 = self.rfm_thresholds["frequency"]
        m_t1, m_t2 = self.rfm_thresholds["monetary"]

        rec = out["recency"].to_numpy(dtype=float)
        freq = out["frequency"].to_numpy(dtype=float)
        mon = out["monetary"].to_numpy(dtype=float)

        out["R_score"] = np.select([rec <= r_t1, rec <= r_t2], [3, 2], default=1).astype(int)
        out["F_score"] = np.select([freq >= f_t2, freq >= f_t1], [3, 2], default=1).astype(int)
        out["M_score"] = np.select([mon >= m_t2, mon >= m_t1], [3, 2], default=1).astype(int)

        out["segment"] = [
            SEGMENT_MAP[(int(r), int(f), int(m))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    def segment_statistics(self, df=None):
        """Store-count and amount proportions per segment (uses processed data by default)."""
        if df is None:
            df = self.processed_df
        return compute_segment_statistics(df)

    # ------------------------------------------------------------------ #
    # Pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        joined = self.data_integration()

        if joined.empty:
            self.processed_df = pd.DataFrame(
                columns=list(joined.columns) + EXTRA_PROCESS_COLUMNS
            )
            return self.processed_df

        rfm_input = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = joined.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags[TAG_COLUMNS], on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"{DETAIL_LINK_BASE}?store_id={s}&biz_id={b}&trans_date={d}"
            for s, b, d in zip(result["store_id"], result["biz_id"], dates)
        ]

        result = result.reset_index(drop=True)
        self.processed_df = result
        return result
