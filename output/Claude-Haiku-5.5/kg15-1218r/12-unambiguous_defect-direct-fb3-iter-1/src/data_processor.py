"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Membership"]
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
DETAIL_LINK_BASE = "https://data.example.com"

# Configurable industry-style RFM thresholds.
RFM_THRESHOLDS = {
    # recency in days: <= high -> score 3 ; <= medium -> score 2 ; otherwise 1 (smaller is better)
    "recency_days": {"high": 30, "medium": 180},
    # average transactions per month: >= high -> 3 ; >= medium -> 2 ; otherwise 1
    "frequency_monthly": {"high": 1.0, "medium": 0.4},
    # average monthly transaction amount: >= high -> 3 ; >= medium -> 2 ; otherwise 1
    "monetary_monthly": {"high": 800.0, "medium": 300.0},
}

GROWTH_RATIO_THRESHOLD = 1.05
STABLE_RATIO_THRESHOLD = 0.95
STL_ITERATIONS = 3
MAX_STL_PERIOD = 12

SEGMENT_NAMES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

# Keys: (R is high, F is high, M is high)
SEGMENT_LOOKUP = {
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
    "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


def segment_statistics(df):
    """Store-count and amount-contribution proportions per segment type."""
    columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
    if df is None or df.empty:
        return pd.DataFrame(columns=columns)
    store_counts = df.groupby("segment")["store_id"].nunique()
    amount_totals = df.groupby("segment")["amount"].sum()
    total_stores = df["store_id"].nunique()
    total_amount = float(df["amount"].sum())

    stats = pd.DataFrame(index=SEGMENT_NAMES)
    stats["store_count"] = store_counts.reindex(SEGMENT_NAMES).fillna(0).astype(int)
    stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
    stats["amount_total"] = amount_totals.reindex(SEGMENT_NAMES).fillna(0.0)
    stats["amount_ratio"] = stats["amount_total"] / total_amount if total_amount else 0.0
    stats.index.name = "segment"
    return stats.reset_index()


class DataProcessor:
    """Loads simulated tables and runs the cleansing, analytics and segmentation pipeline."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.cleaned_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        if store_df is None or sales_df is None or warehouse_df is None:
            raise ValueError("store_df, sales_df and warehouse_df must all be provided")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.integrated_df = None
        self.cleaned_df = None
        self.processed_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded; call load_data() first")

    # ------------------------------------------------------------- integration
    def data_integration(self):
        """Join the store, sales and warehouse tables and apply the high-value filter."""
        self._check_loaded()

        stores = self.store_df.copy()
        if "opening_date" in stores.columns:
            stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        if "a_value_type" in stores.columns:
            stores = stores.loc[stores["a_value_type"] == HIGH_VALUE_TYPE]
        if "private_domain_type" in stores.columns:
            stores = stores.loc[stores["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES)]

        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        wh = self.warehouse_df.drop_duplicates("biz_id")

        joined = stores.merge(sales, on="store_key", how="inner")
        joined = joined.merge(wh, on="biz_id", how="inner", suffixes=("", "_wh"))
        joined = joined.reset_index(drop=True)

        self.integrated_df = joined
        return joined.copy()

    # --------------------------------------------------------------- cleansing
    def data_cleansing(self, df=None):
        """Fill missing brand names, remove null amounts and outliers, deduplicate."""
        if df is None:
            df = self.data_integration()
        data = df.copy()

        if "brand_name" not in data.columns:
            data["brand_name"] = None
        brand = data["brand_name"].astype(object)
        brand_missing = brand.isna() | brand.astype(str).str.strip().eq("")
        data["brand_name"] = brand.mask(brand_missing, DEFAULT_BRAND_NAME)

        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        data = data.loc[data["amount"].notna() & data["trans_date"].notna()]
        data = data.loc[data["amount"] > 0]
        if "opening_date" in data.columns:
            data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")
            data = data.loc[data["trans_date"] >= data["opening_date"]]

        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        data = data.sort_index().reset_index(drop=True)

        self.cleaned_df = data
        return data.copy()

    # ----------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            transactions=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        recency = (now - agg["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame({
            "store_id": agg["store_id"].values,
            "recency": recency.astype(int).values,
            "frequency": (agg["transactions"] / months).astype(float).values,
            "monetary": (agg["total_amount"] / months).astype(float).values,
        })
        return result[columns]

    # ------------------------------------------------------- decomposition
    @staticmethod
    def _loess_smooth(values, window):
        """Local linear regression with tricube weights (LOESS-style smoother)."""
        n = len(values)
        x = np.arange(n, dtype=float)
        half = window // 2
        out = np.empty(n, dtype=float)
        for i in range(n):
            lo = max(0, i - half)
            hi = min(n, i + half + 1)
            xs = x[lo:hi]
            ys = values[lo:hi]
            dist = np.abs(xs - i)
            scale = dist.max() + 1.0
            w = (1.0 - (dist / scale) ** 3) ** 3
            wsum = w.sum()
            if wsum <= 0:
                out[i] = ys.mean()
                continue
            xm = (w * xs).sum() / wsum
            ym = (w * ys).sum() / wsum
            var = (w * (xs - xm) ** 2).sum()
            if var < 1e-12:
                out[i] = ym
            else:
                slope = (w * (xs - xm) * (ys - ym)).sum() / var
                out[i] = ym + slope * (i - xm)
        return out

    @classmethod
    def _stl_decompose(cls, y):
        """Simplified STL: iterated seasonal subseries means and LOESS trend."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n < 4:
            trend = np.full(n, y.mean())
            seasonal = np.zeros(n)
            residual = y - trend
            return trend, seasonal, residual

        period = max(2, min(MAX_STL_PERIOD, n // 2))
        tw = 2 * period + 1
        if tw > n:
            tw = n if n % 2 == 1 else n - 1
        tw = max(tw, 3)

        trend = cls._loess_smooth(y, tw)
        seasonal = np.zeros(n)
        for _ in range(STL_ITERATIONS):
            detrended = y - trend
            seas = np.zeros(n)
            for k in range(period):
                idx = np.arange(k, n, period)
                seas[idx] = detrended[idx].mean()
            seas = seas - seas[:period].mean()
            seasonal = seas
            trend = cls._loess_smooth(y - seasonal, tw)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby(group["trans_date"].dt.to_period("M"))["amount"].sum()
            idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(idx).astype(float)
            series = series.interpolate(limit_direction="both")
            values = series.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(values)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=columns)

    # ----------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id"]].copy()
        if "monetary" in rfm_df.columns:
            base["monetary"] = pd.to_numeric(rfm_df["monetary"], errors="coerce").values
        else:
            base["monetary"] = np.nan

        if decomp_df is not None and not decomp_df.empty and "trend" in decomp_df.columns:
            decomp_part = decomp_df[["store_id", "trend"]].drop_duplicates("store_id")
        else:
            decomp_part = pd.DataFrame({"store_id": pd.Series(dtype=object),
                                        "trend": pd.Series(dtype=float)})

        tags = base.merge(decomp_part, on="store_id", how="left")
        tags["trend"] = pd.to_numeric(tags["trend"], errors="coerce").fillna(tags["monetary"])
        tags["monetary"] = tags["monetary"].fillna(0.0)
        safe_monetary = tags["monetary"].where(tags["monetary"] > 0)
        ratio = (tags["trend"] / safe_monetary).fillna(1.0)
        tags["value_tag"] = np.select(
            [ratio > GROWTH_RATIO_THRESHOLD, ratio >= STABLE_RATIO_THRESHOLD],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return tags[columns].reset_index(drop=True)

    # ------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        rt = RFM_THRESHOLDS["recency_days"]
        ft = RFM_THRESHOLDS["frequency_monthly"]
        mt = RFM_THRESHOLDS["monetary_monthly"]

        out["R_score"] = np.select(
            [out["recency"] <= rt["high"], out["recency"] <= rt["medium"]],
            [3, 2], default=1,
        ).astype(int)
        out["F_score"] = np.select(
            [out["frequency"] >= ft["high"], out["frequency"] >= ft["medium"]],
            [3, 2], default=1,
        ).astype(int)
        out["M_score"] = np.select(
            [out["monetary"] >= mt["high"], out["monetary"] >= mt["medium"]],
            [3, 2], default=1,
        ).astype(int)

        keys = zip(
            (out["R_score"] == 3).tolist(),
            (out["F_score"] == 3).tolist(),
            (out["M_score"] == 3).tolist(),
        )
        out["segment"] = [SEGMENT_LOOKUP[k] for k in keys]
        return out

    # ----------------------------------------------------------- pipeline
    def build_detail_link(self, git_repo, store_key, store_id, trans_date):
        """Repository URI pointing at the warehouse, store and transaction date."""
        date_text = pd.to_datetime(trans_date).strftime("%Y-%m-%d")
        return (
            f"{DETAIL_LINK_BASE}/{git_repo}/stores/{store_key}/{store_id}/{date_text}"
        )

    def process_all(self):
        integrated = self.data_integration()
        cleaned = self.data_cleansing(integrated)
        rfm_input = cleaned[["store_id", "trans_date", "amount"]]

        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        rfm_seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        result = cleaned.merge(
            rfm_seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        if result.empty:
            result["detail_link"] = pd.Series(dtype=object)
        else:
            result["detail_link"] = [
                self.build_detail_link(repo, key, sid, dt)
                for repo, key, sid, dt in zip(
                    result["git_repo"], result["store_key"],
                    result["store_id"], result["trans_date"],
                )
            ]

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        result = result.reset_index(drop=True)
        base_cols = [c for c in PROCESSED_COLUMNS if c in result.columns]
        extra_cols = [c for c in result.columns if c not in base_cols]
        result = result[base_cols + extra_cols]
        self.processed_df = result
        return result.copy()

    def segment_statistics(self, df=None):
        if df is None:
            df = self.processed_df
        return segment_statistics(df)
