"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPES = ("High", "High Value")
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEY = ["biz_id", "trans_date", "store_id"]
STL_PERIOD = 12
GROWTH_THRESHOLD = 0.05

# Configurable industry-style thresholds for RFM tiering
RFM_THRESHOLDS = {
    "recency_weeks": {"high": 4, "medium": 12},     # lower is better
    "frequency": {"high": 4, "medium": 2},          # higher is better
    "monetary": {"high": 1500.0, "medium": 750.0},  # higher is better
}

# (R high, F high, M high) -> segment name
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

PROCESSED_COLUMNS = [
    "biz_id", "store_key", "trans_date", "amount", "store_id", "brand_name",
    "org_path", "private_domain_type", "a_value_type", "opening_date", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


class DataProcessor:
    """Processes loaded store, sales and warehouse tables."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self._sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self._warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

        stores = self._store_df.copy()
        if "brand_name" not in stores.columns:
            stores["brand_name"] = DEFAULT_BRAND_NAME
        stores["brand_name"] = stores["brand_name"].apply(
            lambda v: DEFAULT_BRAND_NAME if pd.isna(v) or str(v).strip() == "" else v
        )
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[
            stores["a_value_type"].isin(HIGH_VALUE_TYPES)
            & stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        ]
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")

        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        warehouse = self._warehouse_df.copy().drop_duplicates(subset=["biz_id"], keep="first")

        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Missing value handling and outlier filtering
        merged = merged[merged["amount"].notna() & merged["trans_date"].notna()]
        merged = merged[(merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])]

        # Deduplication: keep the latest record per composite key
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEY, keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return merged.reset_index(drop=True)

    @staticmethod
    def _prepare_transactions(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = self._prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=cols)

        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            cnt=("amount", "size"),
            total=("amount", "sum"),
        ).reset_index()

        months = np.maximum(1.0, (agg["last_date"] - agg["first_date"]).dt.days.values / 30.0)
        recency = (pd.Timestamp(datetime.now()) - agg["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame({
            "store_id": agg["store_id"].values,
            "recency": recency.astype(int).values,
            "frequency": agg["cnt"].values / months,
            "monetary": agg["total"].values / months,
        })
        return result[cols]

    @staticmethod
    def _stl_like_decompose(y):
        """Simplified additive STL-style decomposition.

        Trend: centered moving average. Seasonal: calendar-month index of the
        detrended series (only when at least two full periods are available).
        Residual: remainder. Returns the latest (trend, seasonal, residual).
        """
        n = len(y.index)
        window = min(STL_PERIOD, n)
        trend = y.rolling(window=window, center=True, min_periods=1).mean()

        seasonal = np.zeros(n)
        if n >= 2 * STL_PERIOD:
            months_arr = np.asarray(y.index.month)
            detrended = y.values - trend.values
            indices = {m: detrended[months_arr == m].mean() for m in np.unique(months_arr)}
            center = float(np.mean(list(indices.values())))
            seasonal = np.array([indices[m] - center for m in months_arr])

        residual = y.values - trend.values - seasonal
        return float(trend.values[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """Return one row per store: store_id, trend, seasonal, residual.

        The decomposed series is the store's average monthly transaction amount
        (mean of transaction amounts within each calendar month).
        """
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = self._prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=cols)

        data["month"] = data["trans_date"].dt.to_period("M")
        records = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].mean()
            idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            y = monthly.reindex(idx).astype(float)
            y = y.fillna(float(y.mean()))
            y.index = idx
            trend, seasonal, residual = self._stl_like_decompose(y)
            records.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(records, columns=cols)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store with value_tag."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan

        monetary = base["monetary"].astype(float).values
        trend = base["trend"].astype(float).values
        with np.errstate(divide="ignore", invalid="ignore"):
            relative_change = np.where(monetary > 0, trend / monetary - 1.0, np.nan)

        tags = np.select(
            [relative_change > GROWTH_THRESHOLD, relative_change < -GROWTH_THRESHOLD],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags}, columns=cols)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        result = rfm_df.copy() if rfm_df is not None else pd.DataFrame()
        if result.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                result[col] = pd.Series(dtype=object)
            return result

        thr = RFM_THRESHOLDS
        recency_weeks = result["recency"].astype(float).values / 7.0
        r_thr = thr["recency_weeks"]
        r_score = np.where(recency_weeks <= r_thr["high"], 3,
                           np.where(recency_weeks <= r_thr["medium"], 2, 1))
        f_thr = thr["frequency"]
        f_vals = result["frequency"].astype(float).values
        f_score = np.where(f_vals >= f_thr["high"], 3, np.where(f_vals >= f_thr["medium"], 2, 1))
        m_thr = thr["monetary"]
        m_vals = result["monetary"].astype(float).values
        m_score = np.where(m_vals >= m_thr["high"], 3, np.where(m_vals >= m_thr["medium"], 2, 1))

        segments = [
            SEGMENT_NAMES[(int(r == 3), int(f == 3), int(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        result["R_score"] = r_score.astype(int)
        result["F_score"] = f_score.astype(int)
        result["M_score"] = m_score.astype(int)
        result["segment"] = segments
        return result

    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        trans = self.data_integration()
        if trans.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = trans[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = trans.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + dates.astype(str)
        )
        return result.reset_index(drop=True)
