"""Data integration, cleansing, feature engineering, RFM segmentation and
pipeline logic for high-value retail store operations analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPES = ("High", "High Value")
VALID_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"

STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]

INTEGRATED_COLUMNS = STORE_COLUMNS + [
    "trans_date",
    "amount",
    "biz_id",
    "git_repo",
]

PROCESSED_COLUMNS = INTEGRATED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]

# Configurable RFM thresholds. Each entry is either None (quantile-based tiers:
# top third -> 3, middle third -> 2, bottom third -> 1) or a tuple (high, mid):
#   recency_weeks : lower is better; score 3 if weeks <= high, 2 if <= mid
#   frequency     : higher is better; score 3 if value >= high, 2 if >= mid
#   monetary      : higher is better; score 3 if value >= high, 2 if >= mid
RFM_THRESHOLDS = {
    "recency_weeks": None,
    "frequency": None,
    "monetary": None,
}

# Key: (R is high, F is high, M is high) -> segment name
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

# value_tag thresholds on trend / average monthly amount ratio
GROWTH_RATIO = 1.05
STABLE_LOWER_RATIO = 0.95


def _norm_key(series):
    """Normalize join key values to stripped strings, keeping missing values."""
    s = series.astype(object)
    return s.where(s.isna(), s.astype(str).str.strip())


def _stl_decompose(values, period=12):
    """Additive STL-style decomposition implemented with numpy/pandas.

    Trend: centered moving average over one seasonal period (or a linear fit
    for short series). Seasonal: mean of detrended values per position in the
    cycle, centered to zero mean. Residual: remainder.
    Returns (trend, seasonal, residual) as numpy arrays of the same length.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return y, y, y
    if n == 1:
        trend = y.copy()
        seasonal = np.zeros(n)
    elif n < 2 * period:
        x = np.arange(n, dtype=float)
        slope, intercept = np.polyfit(x, y, 1)
        trend = intercept + slope * x
        seasonal = np.zeros(n)
    else:
        trend = (
            pd.Series(y)
            .rolling(window=period, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        detrended = y - trend
        pattern = np.array(
            [np.nanmean(detrended[i::period]) for i in range(period)]
        )
        pattern = pattern - pattern.mean()
        seasonal = pattern[np.arange(n) % period]
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _score_dimension(values, thresholds, higher_is_better):
    """Return integer tier scores 1-3 (3 = best tier) for a value array."""
    vals = pd.Series(np.asarray(values, dtype=float))
    if thresholds is None:
        q_low = vals.quantile(1.0 / 3.0)
        q_high = vals.quantile(2.0 / 3.0)
        if higher_is_better:
            hi, mid = q_high, q_low
        else:
            hi, mid = q_low, q_high
    else:
        hi, mid = thresholds

    arr = vals.to_numpy()
    if higher_is_better:
        score = np.where(arr >= hi, 3, np.where(arr >= mid, 2, 1))
    else:
        score = np.where(arr <= hi, 3, np.where(arr <= mid, 2, 1))
    return score.astype(int)


class DataProcessor:
    """Runs the integration, cleansing, feature engineering and segmentation pipeline."""

    def __init__(self, rfm_thresholds=None):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.rfm_thresholds = dict(RFM_THRESHOLDS)
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = (
            store_df.copy() if store_df is not None else pd.DataFrame(columns=STORE_COLUMNS)
        )
        self.sales_df = (
            sales_df.copy()
            if sales_df is not None
            else pd.DataFrame(columns=["trans_date", "store_key", "store_id", "amount", "biz_id"])
        )
        self.warehouse_df = (
            warehouse_df.copy()
            if warehouse_df is not None
            else pd.DataFrame(columns=["biz_id", "git_repo"])
        )

    # ------------------------------------------------------------------
    # Integration: joins and conditional filtering only (no cleansing)
    # ------------------------------------------------------------------
    def data_integration(self):
        """Join the store, sales and warehouse tables and apply the
        high-value store filter. Returns joined rows with all columns.
        Cleansing (null/outlier removal, deduplication, brand fill) is
        performed separately in clean_data()."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        # Store dimension: normalize keys and apply the high-value filter.
        stores = self.store_df.copy()
        for col in STORE_COLUMNS:
            if col not in stores.columns:
                stores[col] = None
        stores["store_key"] = _norm_key(stores["store_key"])
        stores["store_id"] = _norm_key(stores["store_id"])
        stores["a_value_type"] = _norm_key(stores["a_value_type"])
        stores["private_domain_type"] = _norm_key(stores["private_domain_type"])
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[
            stores["a_value_type"].isin(HIGH_VALUE_TYPES)
            & stores["private_domain_type"].isin(VALID_DOMAIN_TYPES)
        ]
        stores = stores.dropna(subset=["store_key"])
        stores = stores.drop_duplicates(subset=["store_key"])[STORE_COLUMNS]

        # Sales detail: normalize keys and types (no row removal here).
        sales = self.sales_df.copy()
        for col in ["trans_date", "store_key", "store_id", "amount", "biz_id"]:
            if col not in sales.columns:
                sales[col] = None
        sales["store_key"] = _norm_key(sales["store_key"])
        sales["biz_id"] = _norm_key(sales["biz_id"])
        sales["store_id"] = _norm_key(sales["store_id"])
        sales = sales.rename(columns={"store_id": "store_id_sales"})
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")

        # Multi-table join: sales <-> store dimension via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")
        merged["store_id"] = merged["store_id"].where(
            merged["store_id"].notna(), merged["store_id_sales"]
        )
        merged = merged.drop(columns=["store_id_sales"])

        # Join with warehouse information via biz_id.
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].copy()
        warehouse["biz_id"] = _norm_key(warehouse["biz_id"])
        warehouse = warehouse.dropna(subset=["biz_id"]).drop_duplicates(subset=["biz_id"])
        result = merged.merge(warehouse, on="biz_id", how="inner")

        result = result.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return result[INTEGRATED_COLUMNS]

    # ------------------------------------------------------------------
    # Cleansing
    # ------------------------------------------------------------------
    def clean_data(self, df=None):
        """Apply missing-value handling, outlier filtering and deduplication
        to integrated rows."""
        if df is None:
            df = self.data_integration()
        if df is None or df.empty:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)

        data = df.copy()
        # Missing value handling for brand names.
        data["brand_name"] = data["brand_name"].apply(
            lambda v: DEFAULT_BRAND if pd.isna(v) or str(v).strip() == "" else v
        )
        # Remove NULL amounts and missing dates.
        data = data.dropna(subset=["amount", "trans_date"])
        # Outlier filtering: non-positive amounts and pre-opening transactions.
        data = data[data["amount"] > 0]
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")
        data = data[data["trans_date"] >= data["opening_date"]]
        # Deduplicate on biz_id + trans_date + store_id, keeping latest by trans_date desc.
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        data = data.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return data[INTEGRATED_COLUMNS]

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency
        (avg monthly transactions), monetary (avg monthly amount)."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna()
        if data.empty:
            return pd.DataFrame(columns=cols)

        now = pd.Timestamp(datetime.now())
        rows = []
        for store_id, g in data.groupby("store_id"):
            last = g["trans_date"].max()
            first = g["trans_date"].min()
            recency = max(int((now - last).days), 0)
            months = max((last - first).days / 30.0, 1.0)
            frequency = len(g) / months
            monetary = g["amount"].sum() / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    # ------------------------------------------------------------------
    # Time series decomposition
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """One row per store with latest trend, seasonal and residual values
        of the store's monthly transaction amount series (STL-style)."""
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna()

        rows = []
        for store_id, g in data.groupby("store_id"):
            series = g.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").sum()
            y = monthly.to_numpy(dtype=float)
            if len(y) == 0 or np.isnan(y).all():
                continue
            trend, seasonal, residual = _stl_decompose(y, period=12)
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
        """One row per store with value_tag derived from RFM monetary level
        and STL trend relative to the store's average monthly amount."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        if decomp_df is not None and not decomp_df.empty and "trend" in decomp_df.columns:
            dec = decomp_df[["store_id", "trend"]]
        else:
            dec = pd.DataFrame({"store_id": pd.Series(dtype=object), "trend": pd.Series(dtype=float)})

        merged = rfm_df[["store_id", "monetary"]].merge(dec, on="store_id", how="left")
        monetary = merged["monetary"].astype(float).replace(0, np.nan)
        ratio = (merged["trend"].astype(float) / monetary).fillna(1.0).to_numpy()

        tags = np.select(
            [
                ratio >= GROWTH_RATIO,
                (ratio >= STABLE_LOWER_RATIO) & (ratio < GROWTH_RATIO),
            ],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.reset_index(drop=True).copy() if rfm_df is not None else pd.DataFrame()
        for col in ["store_id", "recency", "frequency", "monetary"]:
            if col not in out.columns:
                out[col] = pd.Series(dtype=float)
        if out.empty:
            out["R_score"] = pd.Series(dtype=int)
            out["F_score"] = pd.Series(dtype=int)
            out["M_score"] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        weeks = out["recency"].astype(float) / 7.0
        out["R_score"] = _score_dimension(
            weeks, self.rfm_thresholds.get("recency_weeks"), higher_is_better=False
        )
        out["F_score"] = _score_dimension(
            out["frequency"], self.rfm_thresholds.get("frequency"), higher_is_better=True
        )
        out["M_score"] = _score_dimension(
            out["monetary"], self.rfm_thresholds.get("monetary"), higher_is_better=True
        )

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (bool(r == 3), bool(f == 3), bool(m == 3))
            segments.append(SEGMENT_MAP[key])
        out["segment"] = segments
        return out

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        data = self.clean_data(self.data_integration())
        if data.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        rfm = self.calculate_rfm_metrics(data)
        decomp = self.time_series_decomposition(data)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_info = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = data.merge(store_info, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            "repo://{}/detail?store_id={}&date={}".format(
                repo, sid, pd.Timestamp(d).strftime("%Y-%m-%d")
            )
            for repo, sid, d in zip(
                result["git_repo"], result["store_id"], result["trans_date"]
            )
        ]
        return result[PROCESSED_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Segment statistics
    # ------------------------------------------------------------------
    def segment_statistics(self, df):
        """Store count proportion and amount contribution proportion per segment."""
        cols = [
            "segment",
            "store_count",
            "store_count_proportion",
            "amount",
            "amount_contribution_proportion",
        ]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        rows = []
        for seg in SEGMENT_ORDER:
            sub = df[df["segment"] == seg]
            stores = int(sub["store_id"].nunique())
            amount = float(sub["amount"].sum())
            rows.append(
                {
                    "segment": seg,
                    "store_count": stores,
                    "store_count_proportion": round(stores / total_stores, 4) if total_stores else 0.0,
                    "amount": round(amount, 2),
                    "amount_contribution_proportion": round(amount / total_amount, 4) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=cols)
