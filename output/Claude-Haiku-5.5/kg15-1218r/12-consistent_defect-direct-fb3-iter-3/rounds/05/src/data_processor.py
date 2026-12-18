"""Data cleansing, feature engineering, RFM segmentation and value tagging."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """End-to-end processing of high-value store operations data."""

    DEFAULT_BRAND = "Unknown Brand"
    DEFAULT_REPO = "Unknown Repo"
    # PRD uses both 'High' (section 2.1) and 'High Value' (section 1) as the
    # high-value label; both are accepted.
    TARGET_A_VALUE_TYPES = ("High", "High Value")
    VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")

    # Configurable industry thresholds
    # Recency in weeks: <= high -> score 3, <= mid -> score 2, otherwise 1
    # Frequency: average monthly transactions; Monetary: average monthly amount
    DEFAULT_THRESHOLDS = {
        "recency_weeks_high": 4,
        "recency_weeks_mid": 12,
        "frequency_high": 4,
        "frequency_mid": 2,
        "monetary_high": 5000.0,
        "monetary_mid": 1000.0,
    }

    # key: (R is high, F is high, M is high)
    SEGMENT_NAMES = {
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
        "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
        "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
    ]

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.thresholds = dict(self.DEFAULT_THRESHOLDS)
        self.processed_df = None

    # ------------------------------------------------------------ configuration
    def set_thresholds(self, **kwargs):
        """Override configurable RFM thresholds by keyword."""
        for key, value in kwargs.items():
            if key in self.thresholds:
                self.thresholds[key] = value

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    # ------------------------------------------------------- integration
    def data_integration(self):
        """Join and filter the loaded tables.

        Links the store dimension and sales detail via store_key (keeping only
        high-value stores, with brand fill), then links sales detail with
        warehouse information via biz_id. All columns of the joined tables are
        kept.
        """
        if self.store_df is None or self.sales_df is None:
            return pd.DataFrame(columns=self.INTEGRATED_COLUMNS)
        if self.store_df.empty or self.sales_df.empty:
            return pd.DataFrame(columns=self.INTEGRATED_COLUMNS)

        # Store dimension: fill missing brand names, filter high-value stores
        store = self.store_df.copy()
        if "brand_name" in store.columns:
            brand = store["brand_name"].replace("", np.nan)
            store["brand_name"] = brand.fillna(self.DEFAULT_BRAND)
        if "opening_date" in store.columns:
            store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[
            store["a_value_type"].astype(str).str.strip().isin(self.TARGET_A_VALUE_TYPES)
            & store["private_domain_type"].isin(self.VALID_PRIVATE_DOMAIN_TYPES)
        ]
        store = store.drop_duplicates(subset=["store_key"])

        # Sales detail: normalize types only (cleansing happens in process_all)
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        # Link sales detail with store dimension via store_key (all columns kept)
        joined = sales.merge(store, on="store_key", how="inner", suffixes=("_sales", ""))

        # Link with warehouse information via biz_id (all columns kept)
        if self.warehouse_df is not None and not self.warehouse_df.empty:
            warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
            joined = joined.merge(warehouse, on="biz_id", how="left", suffixes=("", "_wh"))
        else:
            joined["git_repo"] = np.nan
        if "git_repo" in joined.columns:
            joined["git_repo"] = joined["git_repo"].fillna(self.DEFAULT_REPO)

        joined = joined.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return joined

    # ------------------------------------------------------- cleansing
    def clean_transactions(self, df):
        """Missing-value removal and outlier filtering on joined transactions:
        drop NULL amounts, amounts <= 0, and transactions dated before the
        store opening date."""
        if df is None or df.empty:
            return df.copy() if df is not None else pd.DataFrame()
        out = df.dropna(subset=["amount", "trans_date", "store_key"])
        out = out[out["amount"] > 0]
        out = out[out["trans_date"] >= out["opening_date"]]
        return out.reset_index(drop=True)

    def deduplicate_transactions(self, df):
        """Deduplicate on biz_id + trans_date + store_id, keeping the latest
        record (first row after sorting by trans_date descending)."""
        if df is None or df.empty:
            return df.copy() if df is not None else pd.DataFrame()
        out = df.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return out.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

    # ---------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency, monetary."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=cols)

        g = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((g["last_date"] - g["first_date"]).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        recency = (now - g["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame({
            "store_id": g["store_id"],
            "recency": recency.astype(int),
            "frequency": (g["txn_count"] / months).round(4),
            "monetary": (g["total_amount"] / months).round(2),
        })
        return result.reset_index(drop=True)

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy() if rfm_df is not None else pd.DataFrame()
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype="object" if col == "segment" else "int64")
            return out

        t = self.thresholds
        weeks = out["recency"].astype(float) / 7.0
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        out["R_score"] = np.where(
            weeks <= t["recency_weeks_high"], 3,
            np.where(weeks <= t["recency_weeks_mid"], 2, 1),
        ).astype(int)
        out["F_score"] = np.where(
            freq >= t["frequency_high"], 3,
            np.where(freq >= t["frequency_mid"], 2, 1),
        ).astype(int)
        out["M_score"] = np.where(
            mon >= t["monetary_high"], 3,
            np.where(mon >= t["monetary_mid"], 2, 1),
        ).astype(int)

        out["segment"] = [
            self.SEGMENT_NAMES[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out.reset_index(drop=True)

    # ------------------------------------------------------ time-series analysis
    @staticmethod
    def _stl_like(values, period=12, inner_iter=2):
        """Simplified STL-style decomposition (moving-average trend plus
        iterative periodic seasonal means). Returns the latest (trend, seasonal,
        residual) values. Implemented with numpy/pandas only."""
        n = len(values)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n < 3:
            trend = float(np.mean(values))
            return trend, 0.0, float(values[-1] - trend)

        window = min(period, n)
        use_season = n >= 2 * period
        seasonal = np.zeros(n)
        trend = np.zeros(n)
        pos = np.arange(n) % period

        for _ in range(inner_iter):
            deseason = values - seasonal
            trend = pd.Series(deseason).rolling(
                window=window, center=True, min_periods=1
            ).mean().to_numpy()
            if use_season:
                detrended = values - trend
                means = np.array([detrended[pos == p].mean() for p in range(period)])
                means = means - means.mean()
                seasonal = means[pos]

        residual = values - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual."""
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=cols)

        d["month"] = d["trans_date"].dt.to_period("M")
        monthly = d.groupby(["store_id", "month"])["amount"].mean()

        rows = []
        for store_id, s in monthly.groupby(level=0):
            series = s.droplevel(0)
            idx = pd.period_range(series.index.min(), series.index.max(), freq="M")
            values = series.reindex(idx, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_like(values)
            rows.append((store_id, trend, seasonal, residual))

        return pd.DataFrame(rows, columns=cols)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "frequency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend", "residual"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
            base["residual"] = 0.0
        base["trend"] = base["trend"].fillna(0.0)
        base["residual"] = base["residual"].fillna(0.0)

        trend_med = base["trend"].median()
        monetary_med = base["monetary"].median()

        growing = base["trend"] >= trend_med
        high_monetary = base["monetary"] >= monetary_med

        tags = np.where(
            growing & high_monetary, "Growth High Value",
            np.where(growing, "Potential High Value", "Stable High Value"),
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        joined = self.data_integration()
        cleaned = self.clean_transactions(joined)
        integrated = self.deduplicate_transactions(cleaned)
        result_cols = list(integrated.columns) + [
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
        ]

        if integrated.empty:
            self.processed_df = pd.DataFrame(columns=result_cols)
            return self.processed_df.copy()

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        seg = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(seg, decomp)

        out = integrated.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id", how="left",
        )
        out = out.merge(tags, on="store_id", how="left")
        out["trans_date"] = pd.to_datetime(out["trans_date"])

        dates = out["trans_date"].dt.strftime("%Y-%m-%d")
        out["detail_link"] = (
            "repo://" + out["git_repo"].astype(str)
            + "/detail?store_id=" + out["store_id"].astype(str)
            + "&date=" + dates
        )

        out = out[result_cols].reset_index(drop=True)
        self.processed_df = out
        return out.copy()
