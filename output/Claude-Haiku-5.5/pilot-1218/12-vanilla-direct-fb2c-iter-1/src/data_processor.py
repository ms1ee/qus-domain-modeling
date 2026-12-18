"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the end-to-end analytics pipeline on loaded store, sales and warehouse tables."""

    HIGH_VALUE_TYPE = "High Value"
    ALLOWED_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
    DEFAULT_BRAND = "Unknown Brand"

    # Configurable industry thresholds
    # Recency (days since last transaction): lower is better.
    R_THRESHOLDS = {"high": 30, "mid": 90}
    # Frequency (average monthly transactions): higher is better.
    F_THRESHOLDS = {"high": 4.0, "mid": 2.0}
    # Monetary (average monthly transaction amount): higher is better.
    M_THRESHOLDS = {"high": 1000.0, "mid": 300.0}

    # Growth/stable tagging parameters
    RECENT_DAYS = 90
    GROWTH_RATIO = 1.05
    STABLE_BAND = 0.05

    # Maximum seasonal period for the STL-style decomposition
    MAX_PERIOD = 12

    # (R high, F high, M high) -> segment
    SEGMENT_MAP = {
        (1, 1, 1): "High-Value Customer",
        (0, 1, 1): "Important Retention Customer",
        (1, 0, 1): "Important Development Customer",
        (0, 0, 1): "Important Recovery Customer",
        (1, 1, 0): "General Value Customer",
        (0, 1, 0): "General Retained Customer",
        (1, 0, 0): "General Development Customer",
        (0, 0, 0): "General New Customer",
    }

    PROCESSED_COLUMNS = [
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
        "recency",
        "frequency",
        "monetary",
        "segment",
        "value_tag",
        "detail_link",
    ]

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: missing value handling and conditional filtering
        stores = self.store_df.copy()
        stores["brand_name"] = stores["brand_name"].fillna(self.DEFAULT_BRAND)
        stores = stores[
            (stores["a_value_type"] == self.HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(self.ALLOWED_PRIVATE_DOMAIN_TYPES))
        ]
        if "opening_date" in stores.columns:
            stores["opening_date"] = pd.to_datetime(stores["opening_date"])

        # Sales detail: missing amount removal
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])

        # Join store dimension with sales via store_key
        df = stores.merge(sales, on="store_key", how="inner")

        # Outlier filtering
        df = df[df["amount"] > 0]
        if "opening_date" in df.columns:
            df = df[df["trans_date"] >= df["opening_date"]]

        # Join sales with warehouse information via biz_id
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        df = df.merge(warehouse, on="biz_id", how="left")
        df["git_repo"] = df["git_repo"].fillna("N/A")

        # Deduplication: composite key, keep latest transaction (trans_date desc, first)
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        df = df.sort_values(["store_id", "trans_date"]).reset_index(drop=True)
        return df

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Compute per-store recency (days), frequency and monetary (monthly averages)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["amount"])
        if d.empty:
            return pd.DataFrame(columns=columns)

        now = datetime.now()
        agg = d.groupby("store_id").agg(
            first=("trans_date", "min"),
            last=("trans_date", "max"),
            cnt=("amount", "size"),
            total=("amount", "sum"),
        ).reset_index()

        recency = (pd.Timestamp(now) - agg["last"]).dt.days.clip(lower=0)
        months = ((agg["last"] - agg["first"]).dt.days / 30.0).clip(lower=1.0)
        frequency = agg["cnt"] / months
        monetary = agg["total"] / months

        return pd.DataFrame(
            {
                "store_id": agg["store_id"].values,
                "recency": recency.astype(int).values,
                "frequency": frequency.astype(float).values,
                "monetary": monetary.astype(float).values,
            }
        )

    # ------------------------------------------------------------------
    # Time series decomposition (STL-style, numpy/pandas only)
    # ------------------------------------------------------------------
    def _decompose(self, y):
        """Return (trend, seasonal, residual) of the latest point of series y."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n < 4:
            trend = float(np.mean(y))
            return trend, 0.0, float(y[-1] - trend)

        period = min(self.MAX_PERIOD, n // 2)
        period = max(2, period)
        trend = pd.Series(y).rolling(window=period, center=True, min_periods=1).mean().values
        detrended = y - trend

        pattern = np.zeros(period)
        for k in range(period):
            vals = detrended[k::period]
            pattern[k] = float(np.mean(vals)) if len(vals) else 0.0
        pattern -= pattern.mean()

        idx = np.arange(n) % period
        seasonal = pattern[idx]
        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount into trend, seasonal, residual."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["amount"]).sort_values("trans_date")

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.set_index("trans_date")["amount"].resample("MS").sum()
            trend, seasonal, residual = self._decompose(monthly.values)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from RFM metrics and STL trend component."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or decomp_df is None or rfm_df.empty or decomp_df.empty:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=columns)

        recent = merged["recency"] <= self.RECENT_DAYS
        growth = (merged["trend"] >= merged["monetary"] * self.GROWTH_RATIO) & recent
        stable = (
            (np.abs(merged["trend"] - merged["monetary"]) <= merged["monetary"] * self.STABLE_BAND)
            & recent
        )
        merged["value_tag"] = np.select(
            [growth.values, stable.values],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[columns].reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Add R/F/M scores (1-3, 3 best) and the 8-type customer segment."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        rec = out["recency"].values
        freq = out["frequency"].values
        mon = out["monetary"].values

        out["R_score"] = np.where(
            rec <= self.R_THRESHOLDS["high"],
            3,
            np.where(rec <= self.R_THRESHOLDS["mid"], 2, 1),
        ).astype(int)
        out["F_score"] = np.where(
            freq >= self.F_THRESHOLDS["high"],
            3,
            np.where(freq >= self.F_THRESHOLDS["mid"], 2, 1),
        ).astype(int)
        out["M_score"] = np.where(
            mon >= self.M_THRESHOLDS["high"],
            3,
            np.where(mon >= self.M_THRESHOLDS["mid"], 2, 1),
        ).astype(int)

        segments = []
        for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"]):
            key = (int(r == 3), int(f == 3), int(m == 3))
            segments.append(self.SEGMENT_MAP[key])
        out["segment"] = segments
        return out

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        df = self.data_integration()

        if df.empty:
            self.processed_df = pd.DataFrame(columns=self.PROCESSED_COLUMNS)
            return self.processed_df

        metrics_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = df.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={dt}"
            for repo, sid, dt in zip(result["git_repo"], result["store_id"], date_str)
        ]

        result = result.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self.processed_df = result
        return result
