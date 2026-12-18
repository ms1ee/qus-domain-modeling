"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_LABEL = "High Value"
UNKNOWN_BRAND = "Unknown Brand"
GROWTH_MARGIN = 0.05
STL_PERIOD = 12
DETAIL_LINK_BASE = "https://simulated-retail.local/store-details"

# Recency: lower days are better (score 3 if days <= high).
# Frequency / Monetary: higher is better (score 3 if value >= high).
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 30.0, "medium": 90.0},
    "frequency": {"high": 2.0, "medium": 1.0},
    "monetary": {"high": 3000.0, "medium": 1000.0},
}

# Key: (R_score, F_score, M_score), 3 = high tier for the dimension.
SEGMENT_TABLE = {
    (3, 3, 3): "High-Value Customer",
    (1, 3, 3): "Important Retention Customer",
    (3, 1, 3): "Important Development Customer",
    (1, 1, 3): "Important Recovery Customer",
    (3, 3, 1): "General Value Customer",
    (1, 3, 1): "General Retained Customer",
    (3, 1, 1): "General Development Customer",
    (1, 1, 1): "General New Customer",
}

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_COLUMNS = ["segment", "R_score", "F_score", "M_score"]
EXTRA_RESULT_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _stl_decompose(values, period=STL_PERIOD, inner_iterations=2):
    """Simplified STL-style decomposition implemented with numpy/pandas.

    Trend is estimated with a centered moving average (LOESS-like smoother),
    seasonal is the cycle-position mean of the detrended series, and the
    residual is what remains. Without enough history for a full seasonal
    cycle (two periods), the seasonal component is zero.
    """
    y = np.asarray(values, dtype=float)
    n = y.size
    if n == 0:
        return np.zeros(0), np.zeros(0), np.zeros(0)

    use_seasonal = period > 1 and n >= 2 * period
    if use_seasonal:
        window = period if period % 2 == 1 else period + 1
    else:
        window = 3

    seasonal = np.zeros(n)
    trend = np.zeros(n)
    iterations = inner_iterations if use_seasonal else 1

    for _ in range(iterations):
        deseasonalized = y - seasonal
        trend = (
            pd.Series(deseasonalized)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        if use_seasonal:
            detrended = y - trend
            pos = np.arange(n) % period
            means = np.array(
                [detrended[pos == k].mean() for k in range(period)]
            )
            means = means - means.mean()
            seasonal = means[pos]

    residual = y - trend - seasonal
    return trend, seasonal, residual


def _segment_for(r_score, f_score, m_score):
    """Map dimension scores to a segment; only score 3 counts as high."""
    key = (
        3 if int(r_score) == 3 else 1,
        3 if int(f_score) == 3 else 1,
        3 if int(m_score) == 3 else 1,
    )
    return SEGMENT_TABLE[key]


def _normalize_key(series):
    """Normalize join keys so that equal IDs match across int/float/str types.

    Integral numeric values (1, 1.0, "1") map to the same string ("1").
    Non-numeric identifiers (e.g. "BIZ001") are kept as stripped strings.
    """
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().all():
        return numeric.map(
            lambda v: str(int(v)) if float(v).is_integer() else str(v)
        )
    return series.astype(str).str.strip()


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self, thresholds=None):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._thresholds = {
            dim: dict(vals) for dim, vals in DEFAULT_RFM_THRESHOLDS.items()
        }
        if thresholds:
            for dim, vals in thresholds.items():
                if dim in self._thresholds:
                    self._thresholds[dim].update(vals)

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        """Store copies of the three simulated source tables."""
        self._store_df = (
            store_df.copy() if store_df is not None else pd.DataFrame()
        )
        self._sales_df = (
            sales_df.copy() if sales_df is not None else pd.DataFrame()
        )
        self._warehouse_df = (
            warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        )

    def _require_loaded(self):
        if (
            self._store_df is None
            or self._sales_df is None
            or self._warehouse_df is None
        ):
            raise RuntimeError("Call load_data() before using the processor.")

    def data_integration(self):
        """Join the loaded tables and keep only High Value stores.

        - store dimension linked to sales detail via store_key (inner join)
        - sales detail linked to warehouse information via biz_id (left join)
        - stores filtered to a_value_type == 'High Value'
        - missing brand_name filled with 'Unknown Brand'
        All columns of the loaded tables are kept.
        """
        self._require_loaded()

        store = self._store_df.copy()
        brand = store["brand_name"]
        valid_brand = brand.notna() & (brand.astype(str).str.strip() != "")
        store["brand_name"] = brand.where(valid_brand, UNKNOWN_BRAND)
        store["a_value_type"] = store["a_value_type"].astype(str).str.strip()
        store["opening_date"] = pd.to_datetime(
            store["opening_date"], errors="coerce"
        )
        store["_join_store_key"] = _normalize_key(store["store_key"])

        sales = self._sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["_join_store_key"] = _normalize_key(sales["store_key"])
        sales["_join_biz_id"] = _normalize_key(sales["biz_id"])

        # Link store dimension and sales detail via store_key.
        merged = sales.merge(
            store.drop(columns=["store_key"]),
            on="_join_store_key",
            how="inner",
        )

        # Conditional filter: High Value stores only.
        merged = merged[merged["a_value_type"] == HIGH_VALUE_LABEL]

        # Link sales detail with warehouse information via biz_id.
        warehouse = self._warehouse_df.copy()
        warehouse["_join_biz_id"] = _normalize_key(warehouse["biz_id"])
        warehouse = warehouse.drop_duplicates(subset=["_join_biz_id"])
        merged = merged.merge(
            warehouse.drop(columns=["biz_id"]),
            on="_join_biz_id",
            how="left",
        )

        merged = merged.drop(columns=["_join_store_key", "_join_biz_id"])
        return merged.reset_index(drop=True)

    def _cleanse(self, df):
        """Missing-value removal, outlier filtering and deduplication."""
        if df is None or df.empty:
            return df

        data = df.copy()
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")

        # Remove records where amount is NULL.
        data = data[data["amount"].notna() & data["trans_date"].notna()]

        # Outlier filtering: amount <= 0 or trans_date before opening date.
        data = data[
            (data["amount"] > 0)
            & (data["trans_date"] >= data["opening_date"])
        ]

        # Deduplication on biz_id + trans_date + store_id, keeping the first
        # row after sorting by trans_date in descending order.
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return data.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    @staticmethod
    def _prepare_transactions(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["trans_date", "amount"])

    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = self._prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        months = (grouped["last_date"] - grouped["first_date"]).dt.days / 30.0
        months = months.clip(lower=1.0)

        now = pd.Timestamp(datetime.now())
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0)
        frequency = grouped["txn_count"] / months
        monetary = grouped["total_amount"] / months

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.astype(float).values,
                "frequency": frequency.astype(float).values,
                "monetary": monetary.astype(float).values,
            },
            columns=RFM_COLUMNS,
        )

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly transaction amount.

        One row per store: store_id, trend, seasonal, residual (latest values).
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = self._prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        rows = []
        for store_id, grp in data.groupby("store_id"):
            series = (
                grp.set_index("trans_date")["amount"].astype(float).sort_index()
            )
            monthly = series.resample("MS").sum()
            values = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(values)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store: store_id, value_tag."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        rfm = rfm_df[RFM_COLUMNS].copy()
        for col in ["recency", "frequency", "monetary"]:
            rfm[col] = pd.to_numeric(rfm[col], errors="coerce")

        if decomp_df is not None and not decomp_df.empty:
            trend = decomp_df[["store_id", "trend"]]
            merged = rfm.merge(trend, on="store_id", how="left")
        else:
            merged = rfm.copy()
            merged["trend"] = np.nan
        merged["trend"] = merged["trend"].fillna(merged["monetary"])

        median_recency = rfm["recency"].median()
        median_monetary = rfm["monetary"].median()

        growth = merged["trend"] > merged["monetary"] * (1.0 + GROWTH_MARGIN)
        stable = (merged["recency"] <= median_recency) & (
            merged["monetary"] >= median_monetary
        )
        merged["value_tag"] = np.select(
            [growth.to_numpy(), stable.to_numpy()],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and the segment label."""
        out_columns = RFM_COLUMNS + SEGMENT_COLUMNS
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=out_columns)

        out = rfm_df[RFM_COLUMNS].copy().reset_index(drop=True)
        rec = pd.to_numeric(out["recency"], errors="coerce").fillna(np.inf).to_numpy()
        fre = pd.to_numeric(out["frequency"], errors="coerce").fillna(0.0).to_numpy()
        mon = pd.to_numeric(out["monetary"], errors="coerce").fillna(0.0).to_numpy()

        t = self._thresholds
        out["R_score"] = np.select(
            [rec <= t["recency"]["high"], rec <= t["recency"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        out["F_score"] = np.select(
            [fre >= t["frequency"]["high"], fre >= t["frequency"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        out["M_score"] = np.select(
            [mon >= t["monetary"]["high"], mon >= t["monetary"]["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        out["segment"] = [
            _segment_for(r, f, m)
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out[out_columns]

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    @staticmethod
    def build_detail_link(biz_id, store_id, trans_date):
        """Fill the detail-page template with biz ID, store ID and YYYY-MM-DD date."""
        date_text = pd.to_datetime(trans_date).strftime("%Y-%m-%d")
        return (
            f"{DETAIL_LINK_BASE}?biz_id={biz_id}"
            f"&store_id={store_id}&trans_date={date_text}"
        )

    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        integrated = self.data_integration()
        cleansed = self._cleanse(integrated)
        result_columns = list(integrated.columns) + EXTRA_RESULT_COLUMNS
        if cleansed is None or cleansed.empty:
            return pd.DataFrame(columns=result_columns)

        txn = cleansed[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(txn)
        decomp = self.time_series_decomposition(txn)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[
            ["store_id", "recency", "frequency", "monetary", "segment"]
        ]
        features = seg.merge(tags, on="store_id", how="left")

        result = cleansed.merge(features, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_text = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + "?biz_id="
            + result["biz_id"].astype(str)
            + "&store_id="
            + result["store_id"].astype(str)
            + "&trans_date="
            + date_text
        )
        return result[result_columns].reset_index(drop=True)
