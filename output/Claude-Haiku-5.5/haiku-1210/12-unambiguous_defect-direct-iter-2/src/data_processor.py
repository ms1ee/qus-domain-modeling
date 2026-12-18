"""Data integration, cleansing, feature engineering and RFM segmentation.

Only pandas, numpy and the standard library are used. The STL-style
decomposition is implemented directly (centered moving-average trend,
calendar-month seasonal profile, remainder residual) so that no
additional third-party package is required.
"""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Private Domain Group", "Mini Program", "Official Account"]
DEFAULT_BRAND_NAME = "Unknown Brand"
DETAIL_LINK_PREFIX = "repo://"

# Configurable RFM thresholds.
#   recency   : days since last transaction; <= high -> 3, <= medium -> 2, else 1
#   frequency : average monthly transactions; >= high -> 3, >= medium -> 2, else 1
#   monetary  : average monthly transaction amount; >= high -> 3, >= medium -> 2, else 1
RFM_THRESHOLDS = {
    "recency": {"high": 30, "medium": 90},
    "frequency": {"high": 2, "medium": 1},
    "monetary": {"high": 2000, "medium": 800},
}

# (R is high, F is high, M is high) -> segment name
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

TREND_GROWTH_THRESHOLD = 0.02
SEASONAL_PERIOD = 12

PROCESSED_COLUMNS = [
    "biz_id", "trans_date", "store_id", "store_key", "brand_name", "org_path",
    "private_domain_type", "a_value_type", "opening_date", "amount", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


class DataProcessor:
    """Runs cleansing, deduplication, feature engineering and segmentation."""

    def __init__(self, rfm_thresholds=None, growth_threshold=TREND_GROWTH_THRESHOLD,
                 seasonal_period=SEASONAL_PERIOD):
        self.rfm_thresholds = rfm_thresholds if rfm_thresholds is not None else RFM_THRESHOLDS
        self.growth_threshold = growth_threshold
        self.seasonal_period = seasonal_period
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.integrated_df = None
        self.processed_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded; call load_data() first.")

    @staticmethod
    def _is_blank(value):
        if value is None:
            return True
        try:
            if pd.isna(value):
                return True
        except (TypeError, ValueError):
            return False
        return str(value).strip() == ""

    # ------------------------------------------------------------------ #
    # Integration, cleansing and deduplication
    # ------------------------------------------------------------------ #
    def data_integration(self):
        self._check_loaded()

        # Store dimension: fill brand names, keep high-value stores of relevant types.
        stores = self.store_df.copy()
        stores["brand_name"] = stores["brand_name"].apply(
            lambda v: DEFAULT_BRAND_NAME if self._is_blank(v) else v
        )
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES))
        ].copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores.drop_duplicates(subset=["store_key"]).copy()

        # Sales detail: drop NULL amounts, non-positive amounts and invalid dates.
        sales = self.sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales[
            sales["amount"].notna() & (sales["amount"] > 0) & sales["trans_date"].notna()
        ].copy()

        # Link sales to stores via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")

        # Remove transactions earlier than the store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]].copy()

        # Link to warehouse information via biz_id.
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)

        self.integrated_df = merged
        return merged.copy()

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = datetime.now()
        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("trans_date", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        span_months = ((agg["last_date"] - agg["first_date"]).dt.days / 30).clip(lower=1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0)

        return pd.DataFrame({
            "store_id": agg["store_id"].values,
            "recency": recency.values,
            "frequency": (agg["tx_count"] / span_months).values,
            "monetary": (agg["total_amount"] / span_months).values,
        })

    # ------------------------------------------------------------------ #
    # Time-series decomposition (STL-style)
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            series = group.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").mean().interpolate(limit_direction="both")
            monthly = monthly.dropna()
            trend, seasonal, residual = self._decompose_monthly(monthly)
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=columns)

    def _decompose_monthly(self, monthly):
        """Return (relative trend slope, relative seasonal amplitude, relative residual spread)."""
        values = monthly.to_numpy(dtype=float)
        n = len(values)
        if n < 2:
            return 0.0, 0.0, 0.0

        window = max(2, min(self.seasonal_period, n))
        trend = pd.Series(values).rolling(window=window, center=True, min_periods=1).mean().to_numpy()

        seasonal = np.zeros(n)
        if n >= 2 * self.seasonal_period:
            detrended = values - trend
            months = np.asarray(monthly.index.month)
            month_means = pd.Series(detrended).groupby(months).mean()
            seasonal = np.array([float(month_means.get(m, 0.0)) for m in months])
            seasonal = seasonal - seasonal.mean()

        residual = values - trend - seasonal

        mean_level = float(values.mean())
        if mean_level <= 0:
            return 0.0, 0.0, 0.0

        slope = float(np.polyfit(np.arange(n), trend, 1)[0])
        trend_rel = slope / mean_level
        seasonal_rel = float(seasonal.max() - seasonal.min()) / mean_level
        residual_rel = float(residual.std()) / mean_level
        return float(trend_rel), float(seasonal_rel), float(residual_rel)

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        if decomp_df is not None and not decomp_df.empty:
            trend_map = dict(zip(decomp_df["store_id"], decomp_df["trend"]))
        else:
            trend_map = {}

        result = rfm_df[["store_id", "recency"]].copy().reset_index(drop=True)
        trend = result["store_id"].map(trend_map).fillna(0.0).astype(float)
        recency = result["recency"].astype(float)
        stable_recency = self.rfm_thresholds["recency"]["medium"]

        growth = trend > self.growth_threshold
        stable = (trend.abs() <= self.growth_threshold) & (recency <= stable_recency)

        result["value_tag"] = np.select(
            [growth.to_numpy(), stable.to_numpy()],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return result[columns].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        if rfm_df is None or rfm_df.empty:
            out = pd.DataFrame(columns=["store_id", "recency", "frequency", "monetary",
                                        "R_score", "F_score", "M_score", "segment"])
            return out

        out = rfm_df.copy().reset_index(drop=True)
        t = self.rfm_thresholds

        recency = out["recency"].astype(float).to_numpy()
        frequency = out["frequency"].astype(float).to_numpy()
        monetary = out["monetary"].astype(float).to_numpy()

        out["R_score"] = np.select(
            [recency <= t["recency"]["high"], recency <= t["recency"]["medium"]],
            [3, 2], default=1,
        ).astype(int)
        out["F_score"] = np.select(
            [frequency >= t["frequency"]["high"], frequency >= t["frequency"]["medium"]],
            [3, 2], default=1,
        ).astype(int)
        out["M_score"] = np.select(
            [monetary >= t["monetary"]["high"], monetary >= t["monetary"]["medium"]],
            [3, 2], default=1,
        ).astype(int)

        out["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        integrated = self.data_integration()

        if integrated.empty:
            empty = integrated.copy()
            for col in ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]:
                empty[col] = pd.Series(dtype=object)
            self.processed_df = empty
            return empty.copy()

        rfm_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        rfm_full = (
            rfm.merge(tags, on="store_id", how="left")
            .merge(seg[["store_id", "segment"]], on="store_id", how="left")
        )

        result = integrated.merge(
            rfm_full[["store_id", "recency", "frequency", "monetary", "segment", "value_tag"]],
            on="store_id",
            how="left",
        )

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_PREFIX
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/transactions/"
            + dates
        )

        result = result.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self.processed_df = result
        return result.copy()

    # ------------------------------------------------------------------ #
    # Segment statistics
    # ------------------------------------------------------------------ #
    def segment_statistics(self, df=None):
        data = df if df is not None else self.processed_df
        columns = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        if data is None or data.empty:
            return pd.DataFrame(columns=columns)

        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())

        grouped = (
            data.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_sum=("amount", "sum"))
            .reset_index()
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = (
            grouped["amount_sum"] / total_amount if total_amount > 0 else 0.0
        )
        return grouped[columns].sort_values("store_count", ascending=False).reset_index(drop=True)
