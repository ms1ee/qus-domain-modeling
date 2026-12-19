"""Data cleansing, feature engineering, RFM segmentation and pipeline for high-value stores."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPES = ("High", "High Value")
VALID_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"

# Industry-style thresholds. Each tuple is (score-3 cut, score-2 cut).
#   recency_weeks: <= first -> 3 (recent), <= second -> 2, otherwise 1
#   frequency:     >= first -> 3, >= second -> 2, otherwise 1
#   monetary:      >= first -> 3, >= second -> 2, otherwise 1
DEFAULT_RFM_THRESHOLDS = {
    "recency_weeks": (4, 12),
    "frequency": (4, 2),
    "monetary": (5000, 1000),
}

STL_PERIOD = 12
GROWTH_RATIO = 1.05
STABLE_RATIO = 0.95

SEGMENT_NAMES = {
    # (R high, F high, M high) -> segment
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}

INTEGRATED_KEY = ["biz_id", "trans_date", "store_id"]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
STL_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag", "trend", "seasonal", "residual"]


def _stl_like_decompose(values, period=STL_PERIOD, n_iter=2):
    """Lightweight STL-style decomposition (moving-average trend + periodic seasonal).

    Returns the latest (trend, seasonal, residual) values of the series.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n == 1:
        return float(y[0]), 0.0, 0.0

    window = period if period % 2 == 1 else period + 1
    window = max(1, min(window, n))
    s = pd.Series(y)
    trend = s.rolling(window, center=True, min_periods=1).mean().to_numpy()

    seasonal = np.zeros(n)
    if n >= 2 * period:
        pos = np.arange(n) % period
        for _ in range(n_iter):
            detrended = y - trend
            season_means = np.array(
                [detrended[pos == k].mean() for k in range(period)]
            )
            season_means = season_means - season_means.mean()
            seasonal = season_means[pos]
            deseason = y - seasonal
            trend = (
                pd.Series(deseason)
                .rolling(window, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )

    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    def __init__(self, rfm_thresholds=None, stl_period=STL_PERIOD):
        self.rfm_thresholds = dict(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)
        self.stl_period = stl_period
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def data_integration(self):
        """Cleanse, filter, join and deduplicate the loaded tables."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        # ---- Store dimension: fill missing brand, filter high-value stores
        stores = self.store_df.copy()
        brand = stores["brand_name"].astype("object")
        missing = brand.isna() | (brand.astype(str).str.strip() == "")
        brand = brand.where(~missing, DEFAULT_BRAND)
        stores["brand_name"] = brand
        stores = stores[
            stores["a_value_type"].isin(HIGH_VALUE_TYPES)
            & stores["private_domain_type"].isin(VALID_DOMAIN_TYPES)
        ].copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # ---- Sales detail: remove NULL amounts, non-positive amounts, bad dates
        sales = self.sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["trans_date"])
        sales = sales[sales["amount"] > 0].copy()

        # ---- Join store dimension and sales via store_key
        merged = sales.merge(stores, on="store_key", how="inner")
        # Outlier: transactions earlier than store opening date
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # ---- Join warehouse information via biz_id
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates("biz_id")
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # ---- Deduplicate on biz_id + trans_date + store_id, keep latest (sorted desc)
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=INTEGRATED_KEY, keep="first")
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

        self.integrated_df = merged
        return merged.copy()

    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (avg monthly txns),
        monetary (avg monthly amount)."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        today = pd.Timestamp(datetime.now().date())

        rows = []
        for store_id, g in data.groupby("store_id"):
            first = g["trans_date"].min()
            last = g["trans_date"].max()
            recency = max(0, int((today - last.normalize()).days))
            months = max(1.0, (last - first).days / 30.0)
            frequency = float(len(g)) / months
            monetary = float(g["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": frequency,
                    "monetary": monetary,
                }
            )
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    def time_series_decomposition(self, df):
        """One row per store: latest trend, seasonal and residual of the monthly
        average transaction amount series (STL-style decomposition)."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=STL_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])

        rows = []
        for store_id, g in data.groupby("store_id"):
            series = (
                g.sort_values("trans_date")
                .set_index("trans_date")["amount"]
                .astype(float)
                .resample("MS")
                .mean()
                .interpolate(limit_direction="both")
            )
            trend, seasonal, residual = _stl_like_decompose(
                series.to_numpy(), period=self.stl_period
            )
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=STL_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from trend vs. monetary level."""
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=TAG_COLUMNS)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[STL_COLUMNS], on="store_id", how="left"
        )
        base = merged["monetary"].replace(0, np.nan)
        ratio = (merged["trend"] / base).replace([np.inf, -np.inf], np.nan).fillna(1.0)

        value_tag = np.where(
            ratio >= GROWTH_RATIO,
            "Growth High Value",
            np.where(ratio >= STABLE_RATIO, "Stable High Value", "Potential High Value"),
        )
        result = pd.DataFrame(
            {
                "store_id": merged["store_id"].values,
                "value_tag": value_tag,
                "trend": merged["trend"].values,
                "seasonal": merged["seasonal"].values,
                "residual": merged["residual"].values,
            },
            columns=TAG_COLUMNS,
        )
        return result

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        df = rfm_df.copy()
        if len(df) == 0:
            for col in ["R_score", "F_score", "M_score"]:
                df[col] = pd.Series(dtype="int64")
            df["segment"] = pd.Series(dtype="object")
            return df

        t = self.rfm_thresholds
        weeks = df["recency"].astype(float) / 7.0
        r_hi, r_mid = t["recency_weeks"]
        f_hi, f_mid = t["frequency"]
        m_hi, m_mid = t["monetary"]

        df["R_score"] = np.where(weeks <= r_hi, 3, np.where(weeks <= r_mid, 2, 1)).astype(int)
        freq = df["frequency"].astype(float)
        df["F_score"] = np.where(freq >= f_hi, 3, np.where(freq >= f_mid, 2, 1)).astype(int)
        mon = df["monetary"].astype(float)
        df["M_score"] = np.where(mon >= m_hi, 3, np.where(mon >= m_mid, 2, 1)).astype(int)

        df["segment"] = [
            SEGMENT_NAMES[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        return df

    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        integrated = self.data_integration()
        output_columns = list(integrated.columns) + [
            "recency",
            "frequency",
            "monetary",
            "segment",
            "value_tag",
            "detail_link",
        ]
        if len(integrated) == 0:
            self.processed_df = pd.DataFrame(columns=output_columns)
            return self.processed_df.copy()

        rfm = self.calculate_rfm_metrics(integrated)
        decomp = self.time_series_decomposition(integrated)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_level = seg.merge(tags[["store_id", "value_tag"]], on="store_id", how="left")
        store_level = store_level[["store_id", "recency", "frequency", "monetary", "segment", "value_tag"]]

        result = integrated.merge(store_level, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], date_str)
        ]
        result = result[output_columns].reset_index(drop=True)

        self.processed_df = result
        return result.copy()
