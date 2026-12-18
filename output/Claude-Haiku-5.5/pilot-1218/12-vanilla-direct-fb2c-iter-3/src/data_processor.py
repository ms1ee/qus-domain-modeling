"""Data integration, cleansing, RFM analysis, decomposition and tagging."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
RECENT_DAYS = 90

# Configurable industry thresholds.
# recency (days): score 3 if <= high, score 2 if <= mid, else 1 (lower is better)
# frequency (transactions / month): score 3 if >= high, score 2 if >= mid, else 1
# monetary (average monthly amount): score 3 if >= high, score 2 if >= mid, else 1
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 30, "mid": 90},
    "frequency": {"high": 4, "mid": 2},
    "monetary": {"high": 5000.0, "mid": 1000.0},
}

# key: (R is high, F is high, M is high)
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

PROCESSED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "biz_id", "trans_date", "amount", "git_repo",
    "recency", "frequency", "monetary", "R_score", "F_score", "M_score",
    "segment", "value_tag", "detail_link",
]


class DataProcessor:
    def __init__(self, rfm_thresholds=None):
        self.thresholds = DEFAULT_RFM_THRESHOLDS if rfm_thresholds is None else rfm_thresholds
        self.store_df = pd.DataFrame()
        self.sales_df = pd.DataFrame()
        self.warehouse_df = pd.DataFrame()
        self.processed_df = pd.DataFrame(columns=PROCESSED_COLUMNS)

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    # ------------------------------------------------------------------
    # Extraction, integration, cleansing
    # ------------------------------------------------------------------
    def data_integration(self):
        stores = self.store_df.copy()
        sales = self.sales_df.copy()
        wh = self.warehouse_df.copy()

        # Missing value handling
        stores["brand_name"] = stores["brand_name"].astype(object)
        blank = stores["brand_name"].isna() | stores["brand_name"].astype(str).str.strip().eq("")
        stores.loc[blank, "brand_name"] = "Unknown Brand"

        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[sales["amount"].notna()].copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"])
        stores["opening_date"] = pd.to_datetime(stores["opening_date"])

        # Multi-table join
        df = sales.merge(stores, on="store_key", how="inner")
        df = df.merge(wh, on="biz_id", how="inner")

        # Conditional filtering
        df = df[
            (df["a_value_type"] == HIGH_VALUE_TYPE)
            & (df["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        ]

        # Outlier filtering
        df = df[(df["amount"] > 0) & (df["trans_date"] >= df["opening_date"])]

        # Deduplication on biz_id + trans_date + store_id, keep latest
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        df = df.sort_values(["store_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return df

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        g = d.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        recency = (now - g["last_date"]).dt.days.clip(lower=0)
        months = ((g["last_date"] - g["first_date"]).dt.days / 30.0).clip(lower=1.0)

        out = pd.DataFrame({
            "store_id": g["store_id"],
            "recency": recency.astype(int),
            "frequency": g["txn_count"] / months,
            "monetary": g["total_amount"] / months,
        })
        return out[columns].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Time series decomposition (STL-style, numpy/pandas only)
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        rows = []
        for store_id, g in d.groupby("store_id"):
            s = g.dropna(subset=["amount"]).set_index("trans_date")["amount"].astype(float).sort_index()
            if s.empty:
                rows.append({"store_id": store_id, "trend": 0.0, "seasonal": 0.0, "residual": 0.0})
                continue
            monthly = s.resample("MS").mean()
            y = monthly.interpolate(limit_direction="both").fillna(0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_style_decompose(y)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=columns)

    @staticmethod
    def _stl_style_decompose(y):
        n = len(y)
        if n < 4:
            trend = y.astype(float).copy()
            seasonal = np.zeros(n)
            residual = y - trend - seasonal
            return trend, seasonal, residual

        period = 12 if n >= 24 else max(2, n // 2)
        trend = pd.Series(y).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
        detrended = y - trend
        pattern = np.zeros(period)
        for k in range(period):
            vals = detrended[k::period]
            pattern[k] = float(vals.mean()) if len(vals) else 0.0
        pattern -= pattern.mean()
        seasonal = np.array([pattern[i % period] for i in range(n)])
        residual = y - trend - seasonal
        return trend, seasonal, residual

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        m = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        m["trend"] = m["trend"].fillna(m["monetary"])
        recent = m["recency"] <= RECENT_DAYS
        growing = m["trend"] > m["monetary"]
        m["value_tag"] = np.select(
            [recent & growing, recent],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return m[columns].reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        rt = self.thresholds["recency"]
        ft = self.thresholds["frequency"]
        mt = self.thresholds["monetary"]

        rec = out["recency"].astype(float)
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        out["R_score"] = np.select(
            [rec <= rt["high"], rec <= rt["mid"]], [3, 2], default=1
        ).astype(int)
        out["F_score"] = np.select(
            [freq >= ft["high"], freq >= ft["mid"]], [3, 2], default=1
        ).astype(int)
        out["M_score"] = np.select(
            [mon >= mt["high"], mon >= mt["mid"]], [3, 2], default=1
        ).astype(int)

        out["segment"] = [
            SEGMENT_MAP[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        data = self.data_integration()
        if data.empty:
            self.processed_df = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self.processed_df

        rfm_input = data[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        seg = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)

        seg_cols = seg[["store_id", "recency", "frequency", "monetary",
                        "R_score", "F_score", "M_score", "segment"]]
        result = data.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result.reset_index(drop=True)
        self.processed_df = result
        return result
