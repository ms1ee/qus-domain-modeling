"""Data cleansing, feature engineering, RFM segmentation and pipeline orchestration."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
STL_PERIOD = 12
GROWTH_RECENCY_LIMIT_DAYS = 90

# Configurable RFM thresholds.
#   recency_weeks: score 3 if weeks <= high, score 2 if weeks <= mid, else 1 (lower is better)
#   frequency:     score 3 if avg monthly count >= high, 2 if >= mid, else 1
#   monetary:      score 3 if avg monthly amount >= high, 2 if >= mid, else 1
DEFAULT_RFM_THRESHOLDS = {
    "recency_weeks": {"high": 4, "mid": 12},
    "frequency": {"high": 4, "mid": 2},
    "monetary": {"high": 1000, "mid": 400},
}

SEGMENT_BY_PROFILE = {
    # (R high, F high, M high)
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}
SEGMENT_NAMES = tuple(SEGMENT_BY_PROFILE.values())

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]


def _stl_like_decompose(values, period=STL_PERIOD, iterations=2):
    """
    Additive STL-style decomposition (iterative moving-average trend plus
    seasonal averaging by cycle position). Returns (trend, seasonal, residual) arrays.
    """
    values = np.asarray(values, dtype=float)
    n = len(values)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty, empty
    if n < 2 * period:
        trend = np.full(n, values.mean())
        seasonal = np.zeros(n)
        residual = values - trend - seasonal
        return trend, seasonal, residual

    seasonal = np.zeros(n)
    trend = np.zeros(n)
    positions = np.arange(n) % period
    for _ in range(iterations):
        deseasonalised = values - seasonal
        trend = (
            pd.Series(deseasonalised)
            .rolling(period, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        detrended = values - trend
        pos_means = np.array([detrended[positions == k].mean() for k in range(period)])
        pos_means = pos_means - pos_means.mean()
        seasonal = pos_means[positions]
    residual = values - trend - seasonal
    return trend, seasonal, residual


def _classify_value(monetary, trend, recency_days):
    """Derive value_tag from RFM monetary level and STL trend level."""
    if pd.isna(monetary) or monetary <= 0 or pd.isna(trend):
        return "Stable High Value"
    ratio = trend / monetary
    if ratio >= 1.05 and recency_days <= GROWTH_RECENCY_LIMIT_DAYS:
        return "Growth High Value"
    if ratio < 0.95:
        return "Potential High Value"
    return "Stable High Value"


def _score_higher_better(values, cfg):
    return np.select([values >= cfg["high"], values >= cfg["mid"]], [3, 2], default=1).astype(int)


def _score_lower_better(values, cfg):
    return np.select([values <= cfg["high"], values <= cfg["mid"]], [3, 2], default=1).astype(int)


class DataProcessor:
    """Loads simulated tables, cleans and joins them, and computes store analytics."""

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = self._merge_thresholds(rfm_thresholds)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self._integrated_df = None

    @staticmethod
    def _merge_thresholds(custom):
        merged = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        if custom:
            for key, values in custom.items():
                if key not in merged:
                    raise ValueError(f"Unknown RFM threshold group: {key}")
                merged[key].update(values)
        return merged

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        self._integrated_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ cleansing

    def _clean_store_table(self, store_df):
        df = store_df.copy()
        if df.empty:
            return df
        brand = df["brand_name"].astype(object)
        missing = brand.isna() | (brand.astype(str).str.strip() == "")
        df["brand_name"] = brand.where(~missing, DEFAULT_BRAND)

        a_type = df["a_value_type"].astype(str).str.strip()
        domain = df["private_domain_type"].astype(str).str.strip()
        mask = a_type.isin(HIGH_VALUE_TYPES) & domain.isin(VALID_PRIVATE_DOMAIN_TYPES)
        df = df[mask].copy()

        df["opening_date"] = pd.to_datetime(df["opening_date"], errors="coerce")
        df = df.drop_duplicates(subset=["store_key"], keep="first").reset_index(drop=True)
        return df

    def _clean_sales_table(self, sales_df):
        df = sales_df.copy()
        if df.empty:
            return df
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        df = df[df["amount"].notna() & (df["amount"] > 0)].copy()
        df["trans_date"] = pd.to_datetime(df["trans_date"], errors="coerce")
        df = df[df["trans_date"].notna()].copy()
        df["trans_date"] = df["trans_date"].dt.normalize()
        return df.reset_index(drop=True)

    @staticmethod
    def _deduplicate(df):
        if df.empty:
            return df
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return df

    # ------------------------------------------------------------------ integration

    def data_integration(self):
        """Join, filter and cleanse the loaded tables; return all joined columns."""
        self._check_loaded()
        stores = self._clean_store_table(self.store_df)
        sales = self._clean_sales_table(self.sales_df)

        if stores.empty or sales.empty:
            self._integrated_df = pd.DataFrame()
            return self._integrated_df.copy()

        merged = sales.merge(stores, on="store_key", how="inner", suffixes=("_sale", ""))
        merged = merged[merged["trans_date"] >= merged["opening_date"]]
        merged = self._deduplicate(merged)

        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")
        merged = merged.drop(columns=["store_id_sale"], errors="ignore")
        merged = merged.reset_index(drop=True)

        self._integrated_df = merged
        return merged.copy()

    # ------------------------------------------------------------------ features

    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency, monetary (avg monthly)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        now = pd.Timestamp(datetime.now())

        rows = []
        for store_id, group in data.groupby("store_id"):
            last = group["trans_date"].max()
            first = group["trans_date"].min()
            months = max((last - first).days / 30, 1.0)
            recency = max((now - last).days, 0)
            frequency = len(group) / months
            monetary = group["amount"].sum() / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": int(recency),
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    def time_series_decomposition(self, df):
        """One row per store with trend, seasonal, residual of the monthly transaction amount."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index).astype(float)
            series = series.interpolate(limit_direction="both")
            trend, seasonal, residual = _stl_like_decompose(series.to_numpy(), STL_PERIOD)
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
        """One row per store with value_tag combining RFM metrics and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        decomp_part = (
            decomp_df[["store_id", "trend"]]
            if decomp_df is not None and not decomp_df.empty
            else pd.DataFrame(columns=["store_id", "trend"])
        )
        merged = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_part, on="store_id", how="left"
        )
        tags = [
            _classify_value(m, t, r)
            for m, t, r in zip(merged["monetary"], merged["trend"], merged["recency"])
        ]
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment to the RFM table."""
        df = rfm_df.copy()
        if df.empty:
            for col in ["R_score", "F_score", "M_score"]:
                df[col] = pd.Series(dtype=int)
            df["segment"] = pd.Series(dtype=object)
            return df

        th = self.rfm_thresholds
        weeks = df["recency"].astype(float) / 7.0
        frequency = df["frequency"].astype(float)
        monetary = df["monetary"].astype(float)

        df["R_score"] = _score_lower_better(weeks, th["recency_weeks"])
        df["F_score"] = _score_higher_better(frequency, th["frequency"])
        df["M_score"] = _score_higher_better(monetary, th["monetary"])
        df["segment"] = [
            SEGMENT_BY_PROFILE[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        return df

    # ------------------------------------------------------------------ pipeline

    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        integrated = self.data_integration()
        result_columns = list(integrated.columns) + [
            "recency",
            "frequency",
            "monetary",
            "segment",
            "value_tag",
            "detail_link",
        ]
        if integrated.empty:
            return pd.DataFrame(columns=result_columns)

        rfm_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        store_level = segmented[
            ["store_id", "recency", "frequency", "monetary", "segment"]
        ].merge(tags, on="store_id", how="left")

        result = integrated.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d.strftime('%Y-%m-%d')}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        result = result.reset_index(drop=True)
        return result


def compute_segment_statistics(df):
    """Store-count and amount-contribution proportions for each segment type."""
    columns = [
        "segment",
        "store_count",
        "store_count_proportion",
        "amount",
        "amount_contribution_proportion",
    ]
    if df is None or df.empty:
        return pd.DataFrame(columns=columns)

    total_stores = df["store_id"].nunique()
    total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())
    rows = []
    for segment in SEGMENT_NAMES:
        sub = df[df["segment"] == segment]
        store_count = int(sub["store_id"].nunique())
        amount = float(pd.to_numeric(sub["amount"], errors="coerce").sum())
        rows.append(
            {
                "segment": segment,
                "store_count": store_count,
                "store_count_proportion": store_count / total_stores if total_stores else 0.0,
                "amount": amount,
                "amount_contribution_proportion": amount / total_amount if total_amount else 0.0,
            }
        )
    return pd.DataFrame(rows, columns=columns)
