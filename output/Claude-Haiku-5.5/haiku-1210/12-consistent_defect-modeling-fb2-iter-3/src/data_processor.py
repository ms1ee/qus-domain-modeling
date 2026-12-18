"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPES = ("High", "High Value")
PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
UNKNOWN_BRAND = "Unknown Brand"

# Configurable RFM thresholds.
#   recency: weeks since last transaction (lower is better)
#   frequency: average monthly transactions (higher is better)
#   monetary: average monthly transaction amount (higher is better)
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 4.0, "low": 12.0},
    "frequency": {"high": 4.0, "low": 1.0},
    "monetary": {"high": 5000.0, "low": 1000.0},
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

INTEGRATED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "trans_date",
    "amount",
    "biz_id",
    "git_repo",
]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag", "avg_monthly_amount"]
PROCESSED_COLUMNS = INTEGRATED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "R_score",
    "F_score",
    "M_score",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self):
        self.store_df = pd.DataFrame()
        self.sales_df = pd.DataFrame()
        self.warehouse_df = pd.DataFrame()
        self.rfm_thresholds = {k: dict(v) for k, v in DEFAULT_RFM_THRESHOLDS.items()}

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = self._prepare_store(store_df)
        self.sales_df = self._prepare_sales(sales_df)
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    @staticmethod
    def _prepare_store(store_df):
        if store_df is None:
            return pd.DataFrame()
        out = store_df.copy()
        if "opening_date" in out.columns:
            out["opening_date"] = pd.to_datetime(out["opening_date"], errors="coerce")
        return out

    @staticmethod
    def _prepare_sales(sales_df):
        if sales_df is None:
            return pd.DataFrame()
        out = sales_df.copy()
        if "trans_date" in out.columns:
            out["trans_date"] = pd.to_datetime(out["trans_date"], errors="coerce")
        if "amount" in out.columns:
            out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
        return out

    # ------------------------------------------------------- integration/cleanse
    def data_integration(self):
        """Join, cleanse, filter and deduplicate the loaded tables."""
        required_store = {"store_key", "store_id", "a_value_type", "private_domain_type"}
        required_sales = {"trans_date", "store_key", "amount", "biz_id"}
        required_wh = {"biz_id", "git_repo"}
        if (
            self.store_df.empty
            or self.sales_df.empty
            or self.warehouse_df.empty
            or not required_store.issubset(self.store_df.columns)
            or not required_sales.issubset(self.sales_df.columns)
            or not required_wh.issubset(self.warehouse_df.columns)
        ):
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)

        stores = self.store_df.copy()
        sales = self.sales_df.copy()
        wh = self.warehouse_df.copy()

        # Missing value handling for store dimension.
        if "brand_name" not in stores.columns:
            stores["brand_name"] = np.nan
        stores["brand_name"] = stores["brand_name"].replace("", np.nan).fillna(UNKNOWN_BRAND)
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores["private_domain_type"] = stores["private_domain_type"].astype(str).str.strip()

        # Conditional filtering of high-value stores.
        stores = stores[
            stores["a_value_type"].isin(HIGH_VALUE_TYPES)
            & stores["private_domain_type"].isin(PRIVATE_DOMAIN_TYPES)
        ]

        # Missing value handling for sales detail.
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna()]
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales[sales["trans_date"].notna()]

        wh = wh.drop_duplicates(subset=["biz_id"])[["biz_id", "git_repo"]]

        # Multi-table join: store <-> sales via store_key, sales <-> warehouse via biz_id.
        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged.merge(wh, on="biz_id", how="inner")

        # Outlier filtering: non-positive amounts and transactions before opening.
        merged = merged[(merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])]

        # Deduplication on composite key, retaining latest transaction (trans_date desc, first row).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        merged = merged.reset_index(drop=True)

        for col in INTEGRATED_COLUMNS:
            if col not in merged.columns:
                merged[col] = np.nan
        return merged

    # ---------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), average monthly frequency and average monthly monetary."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        today = pd.Timestamp(datetime.now().date())
        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        agg["recency"] = (today - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        agg["months"] = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["tx_count"].astype(float) / agg["months"]
        agg["monetary"] = agg["total_amount"].astype(float) / agg["months"]
        return agg[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------ time-series decomposition
    def time_series_decomposition(self, df):
        """Decompose the monthly transaction amount of each store (STL-style)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = (
                grp.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
            )
            trend, seasonal, residual = self._stl_components(monthly.to_numpy(dtype=float))
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    @staticmethod
    def _stl_components(values):
        """
        Simplified STL-style additive decomposition.
        Loess smoothing is approximated by a centered moving average (statsmodels is not
        available), seasonality is the mean detrended value at each period position.
        Returns the latest (trend, seasonal, residual) values.
        """
        y = np.asarray(values, dtype=float)
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n < 4:
            level = float(np.mean(y))
            return level, 0.0, float(y[-1] - level)

        period = 12 if n >= 24 else max(2, n // 2)
        window = min(period if period % 2 == 1 else period + 1, n)
        if window % 2 == 0:
            window -= 1
        window = max(window, 1)

        trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()
        detrended = y - trend
        positions = np.arange(n) % period
        seasonal_pattern = np.array(
            [detrended[positions == p].mean() for p in range(period)], dtype=float
        )
        seasonal_pattern = seasonal_pattern - seasonal_pattern.mean()
        seasonal = seasonal_pattern[positions]
        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    # ------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary value and STL trend into value_tag labels."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend = decomp_df[["store_id", "trend"]].copy()
        else:
            trend = pd.DataFrame(columns=["store_id", "trend"])
        merged = base.merge(trend, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(merged["monetary"])

        avg = merged["monetary"].astype(float)
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(avg > 0, merged["trend"].astype(float) / avg, 1.0)
        tags = np.select(
            [ratio >= 1.05, ratio <= 0.95],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame(
            {
                "store_id": merged["store_id"].values,
                "value_tag": tags,
                "avg_monthly_amount": avg.values,
            },
            columns=TAG_COLUMNS,
        )

    # ------------------------------------------------------------ segmentation
    @staticmethod
    def _score(values, thresholds, higher_is_better):
        v = np.asarray(values, dtype=float)
        high = float(thresholds["high"])
        low = float(thresholds["low"])
        if higher_is_better:
            scores = np.where(v >= high, 3, np.where(v < low, 1, 2))
        else:
            scores = np.where(v <= high, 3, np.where(v > low, 1, 2))
        return scores.astype(int)

    def rfm_segmentation(self, rfm_df):
        """Score R, F, M into tiers 1-3 and assign one of 8 segment types."""
        out = rfm_df.copy() if rfm_df is not None else pd.DataFrame(columns=RFM_COLUMNS)
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        weeks = out["recency"].astype(float) / 7.0
        out["R_score"] = self._score(weeks, self.rfm_thresholds["recency"], higher_is_better=False)
        out["F_score"] = self._score(out["frequency"], self.rfm_thresholds["frequency"], True)
        out["M_score"] = self._score(out["monetary"], self.rfm_thresholds["monetary"], True)

        segments = []
        for r, f, m in zip(out["R_score"].tolist(), out["F_score"].tolist(), out["M_score"].tolist()):
            segments.append(SEGMENT_MAP[(r == 3, f == 3, m == 3)])
        out["segment"] = segments
        return out.reset_index(drop=True)

    # ---------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = ["store_id", "recency", "frequency", "monetary", "R_score", "F_score", "M_score", "segment"]
        result = df.merge(seg[seg_cols], on="store_id", how="left")
        result = result.merge(tags[["store_id", "value_tag"]], on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            "repo://" + str(repo) + "/detail?store_id=" + str(sid) + "&date=" + str(d)
            for repo, sid, d in zip(result["git_repo"], result["store_id"], dates)
        ]
        return result[PROCESSED_COLUMNS].reset_index(drop=True)
