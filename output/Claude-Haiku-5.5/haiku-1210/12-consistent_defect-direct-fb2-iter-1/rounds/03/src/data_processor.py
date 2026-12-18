"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
ALLOWED_PRIVATE_DOMAINS = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
DEFAULT_GIT_REPO = "unknown_repo"
DAYS_PER_MONTH = 30
DAYS_PER_WEEK = 7
STL_PERIOD = 12
TREND_TOLERANCE = 0.02  # relative monthly trend beyond which a store is growing/declining

# Configurable RFM industry thresholds
RFM_THRESHOLDS = {
    "recency_weeks_high": 4,     # weeks since last transaction <= 4  -> score 3
    "recency_weeks_mid": 12,     # <= 12 -> score 2, otherwise 1
    "frequency_high": 3.0,       # avg monthly transactions >= 3 -> score 3
    "frequency_mid": 1.0,        # >= 1 -> score 2, otherwise 1
    "monetary_high": 5000.0,     # avg monthly amount >= 5000 -> score 3
    "monetary_mid": 1500.0,      # >= 1500 -> score 2, otherwise 1
}

# (R is high, F is high, M is high) -> segment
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
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]

_TMP_JOIN_KEY = "__join_key__"


def _prepare_join(left, right, key):
    """Return (left, right, join_column) where the join column has compatible dtypes.

    The original key values are never rewritten. When the dtypes differ, temporary
    join columns are created on copies of both frames; the caller must drop them.
    """
    left = left.copy()
    right = right.copy()
    if left[key].dtype == right[key].dtype:
        return left, right, key

    left_is_num = pd.api.types.is_numeric_dtype(left[key])
    right_is_num = pd.api.types.is_numeric_dtype(right[key])
    if left_is_num != right_is_num:
        numeric_side = left[key] if left_is_num else right[key]
        string_side = right[key] if left_is_num else left[key]
        converted = pd.to_numeric(string_side, errors="coerce")
        if converted.notna().all() and numeric_side.dtype is not None:
            if left_is_num:
                right[_TMP_JOIN_KEY] = converted.values
                left[_TMP_JOIN_KEY] = left[key].values
            else:
                left[_TMP_JOIN_KEY] = converted.values
                right[_TMP_JOIN_KEY] = right[key].values
            return left, right, _TMP_JOIN_KEY

    left[_TMP_JOIN_KEY] = left[key].astype(str)
    right[_TMP_JOIN_KEY] = right[key].astype(str)
    return left, right, _TMP_JOIN_KEY


def _merge_on_key(left, right, key, how):
    left_p, right_p, join_col = _prepare_join(left, right, key)
    merged = left_p.merge(right_p, on=join_col, how=how)
    if join_col == _TMP_JOIN_KEY:
        merged = merged.drop(columns=[_TMP_JOIN_KEY])
    return merged


class DataProcessor:
    """Runs the analytics pipeline over the loaded simulated tables."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.store_summary = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        store = store_df.copy()
        sales = sales_df.copy()
        warehouse = warehouse_df.copy()

        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        self.store_df = store
        self.sales_df = sales
        self.warehouse_df = warehouse

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join the loaded store, sales and warehouse tables.

        * store dimension and sales detail are joined on store_key (inner join).
        * sales detail is linked to warehouse information on biz_id (left join,
          so no sales row is lost when a warehouse record is missing).

        Original key values are preserved in the output. The high-value
        conditional filter is applied separately by filter_high_value_stores().
        """
        self._check_loaded()

        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])

        joined = _merge_on_key(self.sales_df, self.store_df, "store_key", how="inner")
        joined = _merge_on_key(joined, warehouse, "biz_id", how="left")
        if "git_repo" in joined.columns:
            joined["git_repo"] = joined["git_repo"].fillna(DEFAULT_GIT_REPO)
        else:
            joined["git_repo"] = DEFAULT_GIT_REPO
        return joined.reset_index(drop=True)

    def filter_high_value_stores(self, df):
        """Keep only high-value stores in the allowed private domain types."""
        if df is None or df.empty:
            return df
        mask = df["a_value_type"].isin(HIGH_VALUE_TYPES) & df[
            "private_domain_type"
        ].isin(ALLOWED_PRIVATE_DOMAINS)
        return df[mask].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Cleansing
    # ------------------------------------------------------------------ #
    def _cleanse(self, df):
        out = df.copy()

        # Missing values
        brand = out["brand_name"].fillna("").astype(str).str.strip()
        out["brand_name"] = brand.where(brand != "", DEFAULT_BRAND)
        out = out[out["amount"].notna()]

        # Outliers
        out = out[out["trans_date"].notna() & out["opening_date"].notna()]
        out = out[out["amount"] > 0]
        out = out[out["trans_date"] >= out["opening_date"]]

        # Deduplication on (biz_id, trans_date, store_id), keep latest by trans_date desc
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        return out.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency, monetary."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = (span_days / DAYS_PER_MONTH).clip(lower=1.0)

        now = datetime.now()
        recency = (now - grouped["last_date"]).dt.days.astype(float)
        frequency = grouped["txn_count"].astype(float) / months
        monetary = grouped["total_amount"].astype(float) / months

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.values,
                "frequency": frequency.values,
                "monetary": monetary.values,
            },
            columns=RFM_COLUMNS,
        )

    @staticmethod
    def _centered_mean(values, window):
        return (
            pd.Series(values, dtype=float)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )

    def _stl_decompose(self, y, period=STL_PERIOD):
        """Simplified STL-style decomposition (moving-average trend + cycle-subseries seasonal).

        Returns (trend, seasonal, residual) arrays of the same length as y.
        """
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n < 4:
            return y.copy(), np.zeros(n), np.zeros(n)

        period = min(period, n // 2)
        window = period if period % 2 == 1 else period + 1
        window = max(window, 3)

        trend = self._centered_mean(y, window)
        seasonal = np.zeros(n)
        idx = np.arange(n) % period

        if period >= 2:
            for _ in range(3):
                detrended = y - trend
                cycle_means = np.array(
                    [detrended[idx == k].mean() for k in range(period)]
                )
                cycle_means = cycle_means - cycle_means.mean()
                seasonal = cycle_means[idx]
                trend = self._centered_mean(y - seasonal, window)

        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """One row per store: store_id, trend (slope per month), seasonal, residual.

        * trend: slope of the STL trend component of monthly transaction amounts
        * seasonal: mean absolute seasonal component
        * residual: standard deviation of the residual component
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = grp.groupby("month")["amount"].sum().sort_index()
            full_range = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_range, fill_value=0.0).to_numpy(dtype=float)

            trend, seasonal, residual = self._stl_decompose(series)
            if len(trend) > 1:
                slope = float(np.polyfit(np.arange(len(trend)), trend, 1)[0])
            else:
                slope = 0.0

            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": float(np.mean(np.abs(seasonal))),
                    "residual": float(np.std(residual)),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store: store_id, value_tag.

        Relative trend = STL trend slope / average monthly amount.
          > +TREND_TOLERANCE  -> "Growth High Value"
          < -TREND_TOLERANCE  -> "Potential High Value" (declining; needs activation)
          otherwise           -> "Stable High Value"
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        if decomp_df is not None and not decomp_df.empty:
            trend_frame = decomp_df[["store_id", "trend"]]
        else:
            trend_frame = pd.DataFrame({"store_id": [], "trend": []})

        merged = rfm_df[["store_id", "monetary"]].merge(
            trend_frame, on="store_id", how="left"
        )
        merged["trend"] = merged["trend"].fillna(0.0)
        base = merged["monetary"].where(merged["monetary"] > 0, np.nan)
        relative_trend = (merged["trend"] / base).fillna(0.0).to_numpy()

        tags = np.select(
            [relative_trend > TREND_TOLERANCE, relative_trend < -TREND_TOLERANCE],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags},
                            columns=["store_id", "value_tag"])

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy()
        if out.empty:
            for col in ("R_score", "F_score", "M_score"):
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        t = RFM_THRESHOLDS
        recency_weeks = out["recency"].to_numpy(dtype=float) / DAYS_PER_WEEK
        frequency = out["frequency"].to_numpy(dtype=float)
        monetary = out["monetary"].to_numpy(dtype=float)

        out["R_score"] = np.select(
            [recency_weeks <= t["recency_weeks_high"], recency_weeks <= t["recency_weeks_mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        out["F_score"] = np.select(
            [frequency >= t["frequency_high"], frequency >= t["frequency_mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        out["M_score"] = np.select(
            [monetary >= t["monetary_high"], monetary >= t["monetary_mid"]],
            [3, 2],
            default=1,
        ).astype(int)

        out["segment"] = [
            SEGMENT_MAP[(bool(r), bool(f), bool(m))]
            for r, f, m in zip(
                out["R_score"].eq(3), out["F_score"].eq(3), out["M_score"].eq(3)
            )
        ]
        return out

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; returns one row per cleansed transaction."""
        integrated = self.data_integration()
        filtered = self.filter_high_value_stores(integrated)
        clean = self._cleanse(filtered)

        result_columns = list(clean.columns) + [
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
        ]
        if clean.empty:
            self.store_summary = pd.DataFrame(
                columns=["store_id", "recency", "frequency", "monetary", "segment", "value_tag"]
            )
            return pd.DataFrame(columns=result_columns)

        rfm_input = clean[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        summary = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        self.store_summary = summary

        result = clean.merge(
            summary[["store_id", "recency", "frequency", "monetary", "segment", "value_tag"]],
            on="store_id",
            how="left",
        )
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result
