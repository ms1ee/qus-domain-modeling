"""Data integration, cleansing, RFM metrics, STL-style decomposition, segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
RELEVANT_PRIVATE_DOMAIN_TYPES = ("Membership", "Community", "Mini Program")
DETAIL_LINK_BASE = "https://"

# (R_high, F_high, M_high) -> segment name. "High" means score 3.
RFM_SEGMENT_MAP = {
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
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
INTEGRATED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
]
PROCESSED_COLUMNS = INTEGRATED_COLUMNS + [
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


def _key_series(series):
    """Normalise a join key column to stripped strings."""
    return series.astype(str).str.strip()


class DataProcessor:
    """Loads simulated tables and runs the cleansing, feature engineering and segmentation pipeline."""

    # Configurable thresholds (industry-style RFM tiers).
    # Recency (days since last transaction): lower is better; <= t0 -> 3, <= t1 -> 2, else 1.
    RECENCY_THRESHOLDS = (30.0, 90.0)
    # Frequency (average monthly transactions): higher is better; >= t0 -> 3, >= t1 -> 2, else 1.
    FREQUENCY_THRESHOLDS = (1.0, 0.5)
    # Monetary (average monthly transaction amount): higher is better; >= t0 -> 3, >= t1 -> 2, else 1.
    MONETARY_THRESHOLDS = (3000.0, 1000.0)

    SEASONAL_PERIOD = 12
    GROWTH_RATIO = 1.05
    POTENTIAL_RATIO = 0.95

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration/cleansing
    def data_integration(self):
        """Cleanse, filter (high-value stores), deduplicate and join the loaded tables."""
        self._check_loaded()

        # Store dimension: fill missing brand names, keep high-value relevant stores.
        store = self._store_df.copy()
        store["store_key"] = _key_series(store["store_key"])
        store["store_id"] = _key_series(store["store_id"])
        brand = store["brand_name"].fillna("").astype(str).str.strip()
        store["brand_name"] = brand.where(brand != "", DEFAULT_BRAND_NAME)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        type_mask = (
            store["a_value_type"].fillna("").astype(str).str.strip() == HIGH_VALUE_TYPE
        ) & store["private_domain_type"].fillna("").astype(str).str.strip().isin(
            RELEVANT_PRIVATE_DOMAIN_TYPES
        )
        store = store[type_mask].drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: remove NULL amounts, invalid dates, non-positive amounts.
        sales = self._sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce").astype(float)
        sales = sales.dropna(subset=["amount"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["trans_date"])
        sales = sales[sales["amount"] > 0]
        sales["store_key"] = _key_series(sales["store_key"])
        sales["biz_id"] = _key_series(sales["biz_id"])

        # Link sales to stores via store_key (inner join keeps only high-value stores).
        merged = sales.merge(store, on="store_key", how="inner")

        # Outlier: transactions earlier than the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest (first after descending sort).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Link sales with warehouse information via biz_id (inner join: only linked rows remain).
        warehouse = self._warehouse_df[["biz_id", "git_repo"]].copy()
        warehouse["biz_id"] = _key_series(warehouse["biz_id"])
        warehouse["git_repo"] = warehouse["git_repo"].astype(str)
        warehouse = warehouse.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        if merged.empty:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)

        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return merged[INTEGRATED_COLUMNS]

    # ------------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        """Per store: recency (days to now), frequency and monetary (both per average month)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["store_id"] = _key_series(data["store_id"])
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = data["amount"].astype(float)

        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        recency = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)

        result = pd.DataFrame({
            "store_id": agg["store_id"].astype(str),
            "recency": recency.to_numpy(),
            "frequency": (agg["tx_count"] / months).to_numpy(dtype=float),
            "monetary": (agg["total_amount"] / months).to_numpy(dtype=float),
        })
        return result[RFM_COLUMNS]

    # ------------------------------------------------------ time-series decomposition
    def time_series_decomposition(self, df):
        """
        Per store: decompose the monthly transaction amount series into trend, seasonal and residual.
        A lightweight STL-style decomposition (moving-average trend, periodic seasonal means,
        remainder residual) is used; the latest component values are returned per store.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["store_id"] = _key_series(data["store_id"])
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = data["amount"].astype(float)

        records = []
        for store_id, group in data.groupby("store_id"):
            series = group.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").sum()  # monthly transaction amount, empty months = 0
            values = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_components(values)
            records.append({
                "store_id": str(store_id),
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(records, columns=DECOMP_COLUMNS)

    def _stl_components(self, values):
        """Return (trend, seasonal, residual) latest values for a monthly series."""
        n = len(values)
        if n == 0:
            return 0.0, 0.0, 0.0
        period = self.SEASONAL_PERIOD
        y = pd.Series(values, dtype=float)

        if n < 2 * period:
            trend_series = y.rolling(window=min(3, n), center=True, min_periods=1).mean()
            seasonal = np.zeros(n)
        else:
            trend_series = y.rolling(window=period, center=True, min_periods=1).mean()
            trend_series = trend_series.rolling(window=2, center=True, min_periods=1).mean()
            detrended = (y - trend_series).to_numpy(dtype=float)
            positions = np.arange(n) % period
            pattern = pd.Series(detrended).groupby(positions).mean()
            pattern = pattern - pattern.mean()
            seasonal = pattern.reindex(positions).to_numpy(dtype=float)

        trend_arr = trend_series.to_numpy(dtype=float)
        residual_arr = values - trend_arr - seasonal
        return float(trend_arr[-1]), float(seasonal[-1]), float(residual_arr[-1])

    # -------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary level and STL trend into a value_tag per store."""
        if rfm_df is None or rfm_df.empty or decomp_df is None or decomp_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        left = rfm_df[["store_id", "monetary"]].copy()
        right = decomp_df[["store_id", "trend"]].copy()
        left["store_id"] = _key_series(left["store_id"])
        right["store_id"] = _key_series(right["store_id"])
        merged = left.merge(right, on="store_id", how="inner")
        ratio = merged["trend"] / merged["monetary"]
        ratio = ratio.replace([np.inf, -np.inf], np.nan).fillna(1.0)

        tags = np.select(
            [ratio >= self.GROWTH_RATIO, ratio >= self.POTENTIAL_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({
            "store_id": merged["store_id"].astype(str).to_numpy(),
            "value_tag": tags,
        })

    # --------------------------------------------------------- RFM segmentation
    @staticmethod
    def _score_higher_better(values, thresholds):
        t0, t1 = thresholds
        return np.select([values >= t0, values >= t1], [3, 2], default=1).astype(int)

    @staticmethod
    def _score_lower_better(values, thresholds):
        t0, t1 = thresholds
        return np.select([values <= t0, values <= t1], [3, 2], default=1).astype(int)

    def rfm_segmentation(self, rfm_df):
        """Add R/F/M scores (1-3) and the 8-way segment label."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        recency = out["recency"].to_numpy(dtype=float)
        frequency = out["frequency"].to_numpy(dtype=float)
        monetary = out["monetary"].to_numpy(dtype=float)

        r_score = self._score_lower_better(recency, self.RECENCY_THRESHOLDS)
        f_score = self._score_higher_better(frequency, self.FREQUENCY_THRESHOLDS)
        m_score = self._score_higher_better(monetary, self.MONETARY_THRESHOLDS)

        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score
        out["segment"] = [
            RFM_SEGMENT_MAP[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out

    # ------------------------------------------------------------- full pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metrics_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(rfm, on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["value_tag"] = result["value_tag"].fillna("Unclassified")
        result["segment"] = result["segment"].fillna("General New Customer")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + result["git_repo"].astype(str)
            + "/stores/" + result["store_id"].astype(str)
            + "/transactions/" + date_str
            + "?store_key=" + result["store_key"].astype(str)
            + "&biz_id=" + result["biz_id"].astype(str)
            + "&trans_date=" + date_str
        )

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return result[PROCESSED_COLUMNS]
