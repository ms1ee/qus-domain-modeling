"""Data integration, cleansing, feature engineering, RFM segmentation and decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the end-to-end analytics pipeline on loaded store, sales and warehouse tables."""

    HIGH_VALUE_TYPE = "High Value"
    DEFAULT_BRAND_NAME = "Unknown Brand"
    DETAIL_LINK_BASE = "https://simulated-data.local/detail"

    # Configurable industry thresholds
    RECENCY_THRESHOLDS = {"high": 30, "mid": 90}          # days since last transaction (lower is better)
    FREQUENCY_THRESHOLDS = {"high": 4.0, "mid": 1.0}      # average monthly transactions (higher is better)
    MONETARY_THRESHOLDS = {"high": 5000.0, "mid": 1000.0} # average monthly amount (higher is better)

    STL_PERIOD = 12
    TREND_THRESHOLD = 0.02  # normalized trend slope threshold for growth/decline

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

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables."""
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def data_integration(self):
        """Join store dimension, sales detail and warehouse information, keeping only High Value stores.

        Returns joined and filtered rows with all their columns.
        """
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data first.")

        # Store dimension: fill missing brand names and apply the High Value filter
        store = self.store_df.copy()
        brand = store["brand_name"].astype("object")
        brand = brand.where(brand.notna() & (brand.astype(str).str.strip() != ""), self.DEFAULT_BRAND_NAME)
        store["brand_name"] = brand
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[store["a_value_type"] == self.HIGH_VALUE_TYPE]

        # Sales detail: the store dimension is the authoritative source for store_id and git_repo
        sales = self.sales_df.copy()
        sales = sales.drop(columns=[c for c in ["store_id", "git_repo"] if c in sales.columns])

        # Link store dimension and sales detail via store_key
        merged = sales.merge(store, on="store_key", how="inner")

        # Link sales detail with warehouse information via biz_id
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        result = merged.merge(warehouse, on="biz_id", how="left")

        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result

    def _cleanse(self, df):
        """Remove NULL/invalid amounts, pre-opening transactions and duplicate records."""
        if df is None or df.empty:
            return df
        result = df.copy()
        result["trans_date"] = pd.to_datetime(result["trans_date"], errors="coerce")
        result["amount"] = pd.to_numeric(result["amount"], errors="coerce")
        result = result.dropna(subset=["amount", "trans_date"])
        result = result[result["amount"] > 0]

        # Outlier filter: transactions before store opening date
        opening = pd.to_datetime(result["opening_date"], errors="coerce")
        result = result[result["trans_date"] >= opening]

        # Deduplication on composite key, keeping the latest record
        result = result.sort_values("trans_date", ascending=False, kind="mergesort")
        result = result.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result

    def calculate_rfm_metrics(self, df):
        """Compute recency (days), frequency (avg monthly transactions) and monetary (avg monthly amount)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        grp = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now())
        span_days = (grp["last_date"] - grp["first_date"]).dt.days.astype(float)
        months = np.maximum(span_days / 30.0, 1.0)

        grp["recency"] = (now - grp["last_date"]).dt.days.clip(lower=0).astype(int)
        grp["frequency"] = grp["txn_count"].astype(float) / months
        grp["monetary"] = grp["total_amount"].astype(float) / months
        return grp[columns].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """Decompose each store's monthly average transaction amount (STL-style).

        Returns one row per store with:
          trend    - normalized slope of the trend component (slope / mean monthly amount)
          seasonal - latest seasonal component value
          residual - latest residual component value
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d["month"] = d["trans_date"].dt.to_period("M")

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.groupby("month")["amount"].mean().sort_index()
            full_index = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_index).astype(float).interpolate(limit_direction="both")
            y = series.to_numpy(dtype=float)
            calendar_months = np.asarray(full_index.month)

            trend, seasonal, residual = self._stl_decompose(y, calendar_months)

            mean_y = float(np.mean(y)) if len(y) else 0.0
            if len(trend) >= 2:
                slope = float(np.polyfit(np.arange(len(trend)), trend, 1)[0])
            else:
                slope = 0.0
            trend_index = slope / mean_y if mean_y != 0 else 0.0

            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend_index),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def _stl_decompose(self, y, calendar_months):
        """Simplified STL-style decomposition: centered moving-average trend,
        per-calendar-month seasonal means, and residual."""
        n = len(y)
        period = self.STL_PERIOD

        if n < 2 * period:
            window = min(3, n)
            trend = pd.Series(y).rolling(window, center=True, min_periods=1).mean().to_numpy(dtype=float)
            seasonal = np.zeros(n)
        else:
            kernel = np.r_[0.5, np.ones(period - 1), 0.5] / period
            trend = np.convolve(y, kernel, mode="same").astype(float)
            half = period // 2
            trend[:half] = np.nan
            trend[n - half:] = np.nan
            trend = pd.Series(trend).interpolate(limit_direction="both").to_numpy(dtype=float)

            detrended = y - trend
            pattern = np.zeros(13)
            for m in range(1, 13):
                vals = detrended[calendar_months == m]
                pattern[m] = float(np.mean(vals)) if len(vals) else 0.0
            pattern[1:] -= pattern[1:].mean()
            seasonal = pattern[calendar_months]

        residual = y - trend - seasonal
        return trend, seasonal, residual

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine trend components with the RFM store set to produce value_tag per store."""
        base = rfm_df[["store_id"]].drop_duplicates().reset_index(drop=True)
        if decomp_df is not None and not decomp_df.empty:
            merged = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            merged = base.assign(trend=np.nan)
        trend = merged["trend"].fillna(0.0).to_numpy(dtype=float)
        thr = self.TREND_THRESHOLD

        tags = np.select(
            [trend > thr, trend < -thr],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        result = pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})
        return result

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment to the RFM metrics."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        rec = pd.to_numeric(out["recency"], errors="coerce").to_numpy(dtype=float)
        freq = pd.to_numeric(out["frequency"], errors="coerce").to_numpy(dtype=float)
        mon = pd.to_numeric(out["monetary"], errors="coerce").to_numpy(dtype=float)

        r_thr = self.RECENCY_THRESHOLDS
        f_thr = self.FREQUENCY_THRESHOLDS
        m_thr = self.MONETARY_THRESHOLDS

        # Recency: fewer days since last transaction is better
        out["R_score"] = np.select(
            [rec <= r_thr["high"], rec <= r_thr["mid"]], [3, 2], default=1
        ).astype(int)
        out["F_score"] = np.select(
            [freq >= f_thr["high"], freq >= f_thr["mid"]], [3, 2], default=1
        ).astype(int)
        out["M_score"] = np.select(
            [mon >= m_thr["high"], mon >= m_thr["mid"]], [3, 2], default=1
        ).astype(int)

        r_list = out["R_score"].tolist()
        f_list = out["F_score"].tolist()
        m_list = out["M_score"].tolist()
        out["segment"] = [
            self.SEGMENT_MAP[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(r_list, f_list, m_list)
        ]
        return out

    def _build_detail_link(self, store_key, store_id, biz_id, trans_date):
        """Build a copyable detail-page URL with all parameters filled in.

        trans_date is written as YYYY-MM-DD.
        """
        date_text = pd.to_datetime(trans_date).strftime("%Y-%m-%d")
        return (
            f"{self.DETAIL_LINK_BASE}"
            f"?store_key={store_key}&store_id={store_id}&biz_id={biz_id}&trans_date={date_text}"
        )

    def process_all(self):
        """Run the whole pipeline; return one row per transaction with analytics columns."""
        joined = self.data_integration()
        df = self._cleanse(joined)
        if df is None or df.empty:
            df = joined.iloc[0:0].copy()
        df["trans_date"] = pd.to_datetime(df["trans_date"])

        rfm = self.calculate_rfm_metrics(df[["store_id", "trans_date", "amount"]])
        decomp = self.time_series_decomposition(df[["store_id", "trans_date", "amount"]])
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        metrics = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = df.merge(metrics, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["detail_link"] = [
            self._build_detail_link(k, s, b, d)
            for k, s, b, d in zip(
                result["store_key"], result["store_id"], result["biz_id"], result["trans_date"]
            )
        ]

        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result
