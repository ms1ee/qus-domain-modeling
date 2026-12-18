"""Data cleansing, feature engineering, RFM segmentation and pipeline for high-value stores."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DETAIL_LINK_TEMPLATE = (
    "https://retail-analytics.example.com/simulated/detail"
    "?store_key={store_key}&store_id={store_id}&biz_id={biz_id}&trans_date={trans_date}"
)
TIME_SERIES_PERIOD = 12
GROWTH_RATIO = 1.05
STABLE_RATIO = 0.95

# Configurable RFM tier thresholds.
# recency: days since last transaction (lower is better)
# frequency: average monthly transactions (higher is better)
# monetary: average monthly transaction amount (higher is better)
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 30.0, "medium": 90.0},
    "frequency": {"high": 1.0, "medium": 0.5},
    "monetary": {"high": 1500.0, "medium": 800.0},
}

# (R is high, F is high, M is high) -> segment name
SEGMENT_NAMES = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}

STORE_REQUIRED = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
]
SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_REQUIRED = ["biz_id", "git_repo"]

PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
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


def _check_columns(df, required, name):
    if df is None:
        raise ValueError(f"{name} is missing")
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{name} is missing columns: {missing}")


def _normalize_key(series):
    """Normalize join keys to trimmed strings so that equal keys always match."""
    return series.astype(str).str.strip()


def _decompose_series(values, month_numbers, period=TIME_SERIES_PERIOD):
    """Simplified STL-style decomposition returning the latest trend, seasonal, residual values."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0
    seasonal = np.zeros(n)
    if n < 2 * period:
        # not enough full cycles for a seasonal component
        trend = pd.Series(y).rolling(window=min(period, n), center=True, min_periods=1).mean().to_numpy()
    else:
        trend = y.copy()
        months = np.asarray(month_numbers)
        for _ in range(3):
            trend = (
                pd.Series(y - seasonal)
                .rolling(window=period, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
            detrended = pd.Series(y - trend)
            month_mean = detrended.groupby(months).mean()
            month_mean = month_mean - month_mean.mean()
            seasonal = np.array([float(month_mean.get(m, 0.0)) for m in months])
    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Runs cleansing, feature engineering, RFM segmentation and the whole pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.rfm_thresholds = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        _check_columns(store_df, STORE_REQUIRED, "store table")
        _check_columns(sales_df, SALES_REQUIRED, "sales table")
        _check_columns(warehouse_df, WAREHOUSE_REQUIRED, "warehouse table")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _ensure_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------- integration/cleanse
    def data_integration(self):
        """Clean, filter, join and deduplicate the loaded tables."""
        self._ensure_loaded()

        # store dimension: normalize keys, fill brand names, keep only high-value stores
        stores = self.store_df.copy()
        stores["store_key"] = _normalize_key(stores["store_key"])
        stores["store_id"] = _normalize_key(stores["store_id"])
        brand = stores["brand_name"].fillna("").astype(str).str.strip()
        brand = brand.where(brand != "", DEFAULT_BRAND_NAME)
        stores["brand_name"] = brand
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[_normalize_key(stores["a_value_type"]) == HIGH_VALUE_TYPE]
        stores = stores.drop_duplicates(subset=["store_key"]).copy()

        # sales detail: normalize keys, remove NULL amounts and invalid dates
        sales = self.sales_df.copy()
        sales["store_key"] = _normalize_key(sales["store_key"])
        sales["biz_id"] = _normalize_key(sales["biz_id"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key"])

        # join store dimension and sales detail via store_key
        joined = sales.merge(stores, on="store_key", how="inner")

        # outlier filtering: non-positive amounts and transactions before opening
        joined = joined[
            (joined["amount"] > 0) & (joined["trans_date"] >= joined["opening_date"])
        ]

        # join warehouse information via biz_id (left join keeps every sales row)
        warehouse = self.warehouse_df.copy()
        warehouse["biz_id"] = _normalize_key(warehouse["biz_id"])
        warehouse = warehouse.drop_duplicates(subset=["biz_id"])
        joined = joined.merge(warehouse, on="biz_id", how="left")

        # deduplication on biz_id + trans_date + store_id, keep latest (first after desc sort)
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        joined = joined.sort_index(kind="mergesort").reset_index(drop=True)
        return joined

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        agg = data.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"].astype(str),
                "recency": recency.astype(int).to_numpy(),
                "frequency": (agg["txn_count"] / months).round(4).to_numpy(),
                "monetary": (agg["total_amount"] / months).round(2).to_numpy(),
            }
        )
        return result.reset_index(drop=True)

    # ------------------------------------------------------ time-series decomposition
    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual (latest values of the monthly series)."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum().sort_index()
            full_range = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_range, fill_value=0.0).astype(float).to_numpy()
            month_numbers = np.array([p.month for p in full_range])
            trend, seasonal, residual = _decompose_series(series, month_numbers)
            rows.append(
                {
                    "store_id": str(store_id),
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        if not rows:
            return pd.DataFrame(columns=columns)
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from RFM metrics and STL trend."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "recency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend = decomp_df[["store_id", "trend"]].copy()
            merged = base.merge(trend, on="store_id", how="left")
        else:
            merged = base.assign(trend=np.nan)

        recency_medium = self.rfm_thresholds["recency"]["medium"]
        tags = []
        for _, row in merged.iterrows():
            tags.append(
                self._tag_from_metrics(row["trend"], row["monetary"], row["recency"], recency_medium)
            )
        result = pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})
        return result.reset_index(drop=True)

    @staticmethod
    def _tag_from_metrics(trend, monetary, recency, recency_medium):
        if pd.isna(trend) or pd.isna(monetary) or float(monetary) <= 0:
            return "Potential High Value"
        ratio = float(trend) / float(monetary)
        if ratio >= GROWTH_RATIO and float(recency) <= recency_medium:
            return "Growth High Value"
        if ratio >= STABLE_RATIO:
            return "Stable High Value"
        return "Potential High Value"

    # ------------------------------------------------------------ RFM segmentation
    @staticmethod
    def _tier_score(values, thresholds, higher_is_better):
        arr = np.asarray(values, dtype=float)
        high = thresholds["high"]
        medium = thresholds["medium"]
        if higher_is_better:
            return np.where(arr >= high, 3, np.where(arr >= medium, 2, 1)).astype(int)
        return np.where(arr <= high, 3, np.where(arr <= medium, 2, 1)).astype(int)

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        r_score = self._tier_score(out["recency"], self.rfm_thresholds["recency"], higher_is_better=False)
        f_score = self._tier_score(out["frequency"], self.rfm_thresholds["frequency"], higher_is_better=True)
        m_score = self._tier_score(out["monetary"], self.rfm_thresholds["monetary"], higher_is_better=True)
        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score
        out["segment"] = [
            SEGMENT_NAMES[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out.reset_index(drop=True)

    # ------------------------------------------------------------ statistics
    def segment_statistics(self, processed_df):
        """Store count proportion and amount contribution proportion per segment."""
        columns = [
            "segment",
            "store_count",
            "store_count_proportion",
            "total_amount",
            "amount_contribution_proportion",
        ]
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(columns=columns)

        total_stores = processed_df["store_id"].nunique()
        total_amount = float(pd.to_numeric(processed_df["amount"], errors="coerce").sum())
        grouped = (
            processed_df.assign(amount=pd.to_numeric(processed_df["amount"], errors="coerce"))
            .groupby("segment")
            .agg(store_count=("store_id", "nunique"), total_amount=("amount", "sum"))
            .reset_index()
        )
        grouped["store_count_proportion"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_contribution_proportion"] = (
            grouped["total_amount"] / total_amount if total_amount else 0.0
        )
        grouped = grouped.sort_values("store_count", ascending=False).reset_index(drop=True)
        return grouped[columns]

    # ------------------------------------------------------------ pipeline
    def process_all(self):
        """Whole pipeline on the loaded data; one row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metric_src = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_src)
        decomp = self.time_series_decomposition(metric_src)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)[["store_id", "segment"]]

        result = df.merge(
            rfm[["store_id", "recency", "frequency", "monetary"]], on="store_id", how="left"
        )
        result = result.merge(segments, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_strs = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            DETAIL_LINK_TEMPLATE.format(
                store_key=key, store_id=sid, biz_id=bid, trans_date=ds
            )
            for key, sid, bid, ds in zip(
                result["store_key"], result["store_id"], result["biz_id"], date_strs
            )
        ]
        result = result.reset_index(drop=True)
        return result[PROCESSED_COLUMNS]
