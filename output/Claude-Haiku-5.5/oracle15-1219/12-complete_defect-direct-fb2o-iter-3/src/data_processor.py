"""Data integration, cleansing, RFM analysis, STL-style decomposition and segmentation."""

import copy
from datetime import datetime
from urllib.parse import urlencode

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the end-to-end analytics pipeline on loaded simulated tables."""

    DEFAULT_BRAND = "Unknown Brand"
    HIGH_VALUE_TYPE = "High Value"
    LINK_BASE = "https://retail-analytics.example.com/detail"

    # Industry-style configurable thresholds.
    # recency: days since last transaction (lower is better)
    # frequency: average monthly transaction count (higher is better)
    # monetary: average monthly transaction amount (higher is better)
    RFM_THRESHOLDS = {
        "recency": {"high": 30, "mid": 90},
        "frequency": {"high": 4.0, "mid": 2.0},
        "monetary": {"high": 5000.0, "mid": 2000.0},
    }

    # Relative trend (STL trend slope / average monthly amount) threshold.
    TREND_RATIO_THRESHOLD = 0.05
    STL_PERIOD = 12

    # Key is "R_high F_high M_high" bits (1 = score 3).
    SEGMENT_CODE_MAP = {
        "111": "High-Value Customer",
        "011": "Important Retention Customer",
        "101": "Important Development Customer",
        "001": "Important Recovery Customer",
        "110": "General Value Customer",
        "010": "General Retained Customer",
        "100": "General Development Customer",
        "000": "General New Customer",
    }
    SEGMENT_NAMES = list(SEGMENT_CODE_MAP.values())

    TRANS_COLUMNS = [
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

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.rfm_thresholds = copy.deepcopy(self.RFM_THRESHOLDS)

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def data_integration(self):
        """Join the loaded tables and keep only high-value stores (all columns kept)."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data first.")

        # Store dimension: fill missing brand names, keep high-value stores only.
        stores = self.store_df.copy()
        brand = stores["brand_name"].astype(object)
        brand_missing = brand.isna() | (brand.astype(str).str.strip() == "")
        stores["brand_name"] = brand.mask(brand_missing, self.DEFAULT_BRAND)
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores = stores[stores["a_value_type"] == self.HIGH_VALUE_TYPE]
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: normalise types only (cleansing happens later).
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        # Link sales with high-value stores via store_key (inner join).
        merged = sales.merge(stores, on="store_key", how="inner")

        # Link sales with warehouse information via biz_id (left join keeps all rows).
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")
        merged = merged.merge(warehouse, on="biz_id", how="left")

        return merged.reset_index(drop=True)

    def _cleanse(self, df):
        """Remove NULL amounts/dates, abnormal amounts and pre-opening transactions."""
        if df is None or df.empty:
            return df
        cleaned = df.dropna(subset=["amount", "trans_date"])
        cleaned = cleaned[cleaned["amount"] > 0]
        cleaned = cleaned[cleaned["trans_date"] >= cleaned["opening_date"]]
        return cleaned.reset_index(drop=True)

    def _deduplicate(self, df):
        """Deduplicate on biz_id + trans_date + store_id, keeping the latest record."""
        if df.empty:
            return df
        ordered = df.sort_values("trans_date", ascending=False, kind="mergesort")
        ordered = ordered.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return ordered.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now())
        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        recency_days = (now - grouped["last_date"]).dt.days.clip(lower=0)
        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency_days.astype(int),
                "frequency": (grouped["txn_count"] / months).astype(float),
                "monetary": (grouped["total_amount"] / months).astype(float),
            }
        )
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Time series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """Return one row per store: store_id, trend, seasonal, residual.

        trend    -> slope of the trend component (amount change per month)
        seasonal -> peak-to-peak amplitude of the seasonal component
        residual -> standard deviation of the residual component
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date"])
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = grp.groupby("month")["amount"].sum().sort_index()
            idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            y = monthly.reindex(idx, fill_value=0.0).to_numpy(dtype=float)

            trend, seasonal, resid = self._stl_like(y)
            if len(trend) >= 2:
                slope = float(np.polyfit(np.arange(len(trend)), trend, 1)[0])
            else:
                slope = 0.0
            seasonal_amp = float(np.ptp(seasonal)) if len(seasonal) else 0.0
            resid_std = float(np.std(resid)) if len(resid) else 0.0

            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": seasonal_amp,
                    "residual": resid_std,
                }
            )

        if not rows:
            return pd.DataFrame(columns=columns)
        return pd.DataFrame(rows, columns=columns)

    def _stl_like(self, y):
        """Simplified STL: iterative moving-average trend and periodic seasonal."""
        n = len(y)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty

        period = self.STL_PERIOD
        window = max(1, min(period, n))
        seasonal = np.zeros(n)
        trend = np.zeros(n)

        for _ in range(2):
            deseason = y - seasonal
            trend = (
                pd.Series(deseason)
                .rolling(window=window, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
            detrended = y - trend
            if n >= 2 * period:
                pattern = np.zeros(period)
                for k in range(period):
                    vals = detrended[k::period]
                    pattern[k] = vals.mean() if len(vals) else 0.0
                pattern -= pattern.mean()
                seasonal = np.array([pattern[i % period] for i in range(n)])
            else:
                seasonal = np.zeros(n)

        resid = y - trend - seasonal
        return trend, seasonal, resid

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store with value_tag."""
        if rfm_df is None or decomp_df is None or len(rfm_df) == 0 or len(decomp_df) == 0:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        monetary = merged["monetary"].replace(0, np.nan)
        trend_ratio = (merged["trend"] / monetary).fillna(0.0)
        thr = self.TREND_RATIO_THRESHOLD

        tags = np.select(
            [trend_ratio > thr, trend_ratio < -thr],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"], "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        t = self.rfm_thresholds
        rec = out["recency"].astype(float)
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        out["R_score"] = np.where(
            rec <= t["recency"]["high"], 3, np.where(rec <= t["recency"]["mid"], 2, 1)
        ).astype(int)
        out["F_score"] = np.where(
            freq >= t["frequency"]["high"], 3, np.where(freq >= t["frequency"]["mid"], 2, 1)
        ).astype(int)
        out["M_score"] = np.where(
            mon >= t["monetary"]["high"], 3, np.where(mon >= t["monetary"]["mid"], 2, 1)
        ).astype(int)

        r_bit = (out["R_score"] == 3).astype(int).astype(str)
        f_bit = (out["F_score"] == 3).astype(int).astype(str)
        m_bit = (out["M_score"] == 3).astype(int).astype(str)
        code = r_bit + f_bit + m_bit
        out["segment"] = code.map(self.SEGMENT_CODE_MAP)
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def _build_detail_link(self, row):
        """Build a copyable detail-page URL with all identifying parameters."""
        params = {
            "store_id": str(row["store_id"]),
            "store_key": str(row["store_key"]),
            "biz_id": str(row["biz_id"]),
            "trans_date": pd.Timestamp(row["trans_date"]).strftime("%Y-%m-%d"),
        }
        return f"{self.LINK_BASE}?{urlencode(params)}"

    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        joined = self.data_integration()
        cleaned = self._cleanse(joined)
        trans = self._deduplicate(cleaned)
        result_columns = self.TRANS_COLUMNS + [
            "recency",
            "frequency",
            "monetary",
            "segment",
            "value_tag",
            "detail_link",
        ]
        if trans.empty:
            return pd.DataFrame(columns=result_columns)

        rfm = self.calculate_rfm_metrics(trans)
        decomp = self.time_series_decomposition(trans)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_info = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = trans.merge(store_info, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [self._build_detail_link(row) for _, row in result.iterrows()]

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        result = result.reset_index(drop=True)
        return result[result_columns]

    def segment_statistics(self, df):
        """Store count and transaction amount proportions for each segment."""
        columns = [
            "segment",
            "store_count",
            "store_ratio",
            "amount_total",
            "amount_ratio",
        ]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        store_level = df.drop_duplicates(subset=["store_id"])[["store_id", "segment"]]
        counts = store_level.groupby("segment").size()
        amounts = df.groupby("segment")["amount"].sum()

        stats = pd.DataFrame({"store_count": counts, "amount_total": amounts})
        stats = stats.reindex(self.SEGMENT_NAMES, fill_value=0)
        stats.index.name = "segment"
        stats = stats.reset_index()

        total_stores = stats["store_count"].sum()
        total_amount = stats["amount_total"].sum()
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores > 0 else 0.0
        stats["amount_ratio"] = stats["amount_total"] / total_amount if total_amount > 0 else 0.0
        return stats[columns]
