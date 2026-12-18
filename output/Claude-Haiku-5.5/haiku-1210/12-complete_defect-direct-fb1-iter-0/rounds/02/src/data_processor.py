"""Data cleansing, feature engineering, RFM segmentation and pipeline orchestration.

Time-series decomposition is implemented with a dependency-free STL-style
procedure (centered moving-average trend, seasonal means by calendar month,
and remainder residual), since only pandas and numpy are available.
"""

from datetime import datetime

import numpy as np
import pandas as pd


# Configurable industry thresholds.
#   recency   : days since last transaction; (best_max, mid_max) -> <=best_max=3, <=mid_max=2, else 1
#   frequency : average monthly transactions; (mid_min, high_min) -> >=high_min=3, >=mid_min=2, else 1
#   monetary  : average monthly amount; None -> terciles of the data, or (mid_min, high_min) tuple
DEFAULT_THRESHOLDS = {
    "recency": (90, 180),
    "frequency": (2.0, 4.0),
    "monetary": None,
}

DETAIL_BASE_URL = "http://localhost:8080/details"

# (R is high, F is high, M is high) -> segment name (standard 8-segment RFM table)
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

SEGMENT_NAMES = list(SEGMENT_MAP.values())


class DataProcessor:
    def __init__(self, thresholds=None):
        self.thresholds = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.processed_df = None

    # ------------------------------------------------------------------
    # Loading and integration / cleansing
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.integrated_df = None
        self.processed_df = None

    def data_integration(self) -> pd.DataFrame:
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

        # --- store dimension: missing brand fill and high-value filter ---
        store = self.store_df.copy()
        brand = store["brand_name"].fillna("").astype(str).str.strip()
        brand = brand.mask(brand == "", "Unknown Brand")
        store["brand_name"] = brand
        store = store[store["a_value_type"].astype(str).str.strip() == "High Value"].copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # --- sales detail: missing amount, non-positive amount, bad dates ---
        sales = self.sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["trans_date"])
        sales = sales[sales["amount"] > 0]

        # --- join sales with store dimension (filters to high-value stores) ---
        merged = sales.merge(store, on="store_key", how="inner")

        # --- outlier: transactions before store opening date ---
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # --- join with warehouse information via biz_id ---
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates("biz_id")
        merged = merged.merge(warehouse, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna("UNKNOWN")

        # --- deduplication on (biz_id, trans_date, store_id), keep latest ---
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.integrated_df = merged
        return merged.copy()

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)

        columns = ["store_id", "recency", "frequency", "monetary"]
        if data.empty:
            return pd.DataFrame(columns=columns)

        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)

        agg["recency"] = (now - agg["last_date"]).dt.days.astype(int)
        agg["frequency"] = agg["txn_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[columns]

    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """STL-style decomposition of each store's monthly transaction amount.

        Per store, the monthly amount series is decomposed into trend, seasonal
        and residual parts. Output values:
          trend    : net change of the trend component over the series (last - first)
          seasonal : seasonal component at the latest month
          residual : residual component at the latest month
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)
        if data.empty:
            return pd.DataFrame(columns=columns)

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.set_index("trans_date")["amount"].resample("MS").sum()
            if monthly.empty:
                continue
            y = monthly.to_numpy(dtype=float)
            n = len(y)

            window = max(1, min(12, n))
            trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()

            months = monthly.index.month.to_numpy()
            if n >= 24:
                detrended = pd.Series(y - trend).groupby(months).mean()
                detrended = detrended - detrended.mean()
                seasonal = pd.Series(months).map(detrended).to_numpy(dtype=float)
            else:
                seasonal = np.zeros(n)

            residual = y - trend - seasonal
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1] - trend[0]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })

        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        if rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "frequency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        if "trend" not in base.columns:
            base["trend"] = 0.0
        base["trend"] = base["trend"].fillna(0.0)

        median_monetary = base["monetary"].median()
        median_frequency = base["frequency"].median()

        growth = base["trend"] > 0
        stable = (base["monetary"] >= median_monetary) | (base["frequency"] >= median_frequency)

        base["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return base[["store_id", "value_tag"]].reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    @staticmethod
    def _score(values, bounds, higher_is_better: bool) -> pd.Series:
        series = pd.to_numeric(pd.Series(values), errors="coerce").astype(float)
        if bounds is None:
            valid = series.dropna()
            if valid.empty:
                lo, hi = np.nan, np.nan
            else:
                lo, hi = valid.quantile([1 / 3, 2 / 3]).tolist()
        else:
            lo, hi = bounds

        if higher_is_better:
            score = np.where(series >= hi, 3, np.where(series >= lo, 2, 1))
        else:
            score = np.where(series <= lo, 3, np.where(series <= hi, 2, 1))
        return pd.Series(score, index=series.index, dtype=int)

    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        result = rfm_df.copy()
        result["R_score"] = self._score(result["recency"], self.thresholds["recency"], higher_is_better=False)
        result["F_score"] = self._score(result["frequency"], self.thresholds["frequency"], higher_is_better=True)
        result["M_score"] = self._score(result["monetary"], self.thresholds["monetary"], higher_is_better=True)

        segments = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(result["R_score"], result["F_score"], result["M_score"])
        ]
        result["segment"] = pd.Series(segments, index=result.index, dtype=object)
        return result

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self) -> pd.DataFrame:
        integrated = self.data_integration()
        base_cols = list(integrated.columns)
        extra_cols = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]

        if integrated.empty:
            empty = integrated.copy()
            for col in extra_cols:
                empty[col] = pd.Series(dtype=object)
            self.processed_df = empty
            return empty.copy()

        rfm_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)

        result = integrated.merge(
            segments[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id", how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"{DETAIL_BASE_URL}/store/{sid}/transaction?date={d}"
            for sid, d in zip(result["store_id"], date_str)
        ]

        result = result[base_cols + extra_cols].reset_index(drop=True)
        self.processed_df = result
        return result.copy()
