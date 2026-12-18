"""Data integration, cleansing, RFM metrics, STL-style decomposition and segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High Value", "High")
PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"

# Configurable industry-style thresholds.
# Recency: weeks since last transaction, lower is better (<= high -> 3, <= medium -> 2, else 1).
# Frequency: average monthly transactions, higher is better (>= high -> 3, >= medium -> 2, else 1).
# Monetary: average monthly transaction amount, higher is better (>= high -> 3, >= medium -> 2, else 1).
RFM_THRESHOLDS = {
    "recency_weeks": {"high": 4.0, "medium": 12.0},
    "frequency": {"high": 1.0, "medium": 0.5},
    "monetary": {"high": 1500.0, "medium": 600.0},
}

# Key: (R is high, F is high, M is high); only score 3 counts as high.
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

# value_tag rule: ratio = latest STL trend / average monthly amount (monetary)
VALUE_TAG_GROWTH_RATIO = 1.05
VALUE_TAG_STABLE_RATIO = 0.95

INTEGRATED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "trans_date", "amount", "biz_id", "git_repo",
]
EXTRA_PROCESSED_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


def _finite(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0.0
    return value if np.isfinite(value) else 0.0


class DataProcessor:
    """Loads simulated tables, cleanses and integrates them, and computes analytics."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.integrated_df = None
        self.processed_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("load_data must be called before using the processor")

    # --------------------------------------------------------- cleansing helpers
    def _filter_stores(self, stores):
        s = stores.copy()
        if "brand_name" in s.columns:
            s["brand_name"] = s["brand_name"].apply(
                lambda v: DEFAULT_BRAND_NAME if pd.isna(v) or str(v).strip() == "" else v
            )
        mask = s["a_value_type"].isin(HIGH_VALUE_TYPES) & s["private_domain_type"].isin(PRIVATE_DOMAIN_TYPES)
        return s[mask].copy()

    def _clean_sales(self, sales):
        s = sales.copy()
        s["amount"] = pd.to_numeric(s["amount"], errors="coerce")
        s = s[s["amount"].notna()]
        s["trans_date"] = pd.to_datetime(s["trans_date"])
        s = s[s["amount"] > 0]
        return s.copy()

    # ------------------------------------------------------------ integration
    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._check_loaded()

        stores = self._filter_stores(self.store_df)
        sales = self._clean_sales(self.sales_df)
        # store_id is taken from the store dimension table after the join
        sales = sales.drop(columns=["store_id"], errors="ignore")

        merged = sales.merge(stores, on="store_key", how="inner")

        if "opening_date" in merged.columns and not merged.empty:
            opening = pd.to_datetime(merged["opening_date"], errors="coerce")
            merged = merged[opening.isna() | (merged["trans_date"] >= opening)].copy()

        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest (first after desc sort)
        if not merged.empty:
            merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
            merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        merged = merged.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        merged = merged.reset_index(drop=True)
        self.integrated_df = merged
        return merged.copy()

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (avg monthly tx), monetary (avg monthly amount)."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d[d["amount"].notna()]
        if d.empty:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now())
        g = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        g["recency"] = (now - g["last_date"]).dt.days.clip(lower=0)
        months = ((g["last_date"] - g["first_date"]).dt.days / 30.0).clip(lower=1.0)
        g["frequency"] = g["tx_count"] / months
        g["monetary"] = g["total_amount"] / months
        return g[columns].reset_index(drop=True)

    # ------------------------------------------------------ decomposition
    @staticmethod
    def _stl_like_decompose(monthly, period=12):
        """STL-style decomposition (centered moving-average trend + seasonal means).

        Returns the latest (trend, seasonal, residual) values as floats.
        """
        n = len(monthly)
        if n == 0:
            return 0.0, 0.0, 0.0
        y = monthly.astype(float)
        window = period if n >= period else n
        trend = y.rolling(window=window, center=True, min_periods=1).mean()
        detrended = y - trend

        if n >= 2 * period:
            month_idx = y.index.month
            seasonal_means = detrended.groupby(month_idx).mean()
            seasonal_means = seasonal_means - seasonal_means.mean()
            seasonal = pd.Series(
                seasonal_means.reindex(month_idx).fillna(0.0).to_numpy(), index=y.index
            )
        else:
            seasonal = pd.Series(0.0, index=y.index)

        residual = y - trend - seasonal
        return _finite(trend.iloc[-1]), _finite(seasonal.iloc[-1]), _finite(residual.iloc[-1])

    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual (latest component values)."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d[d["amount"].notna()]
        if d.empty:
            return pd.DataFrame(columns=columns)

        rows = []
        for store_id, grp in d.groupby("store_id"):
            series = grp.set_index("trans_date")["amount"].astype(float).sort_index()
            monthly = series.resample("MS").sum()
            trend, seasonal, residual = self._stl_like_decompose(monthly)
            rows.append(
                {"store_id": store_id, "trend": trend, "seasonal": seasonal, "residual": residual}
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag based on trend vs. average monthly amount."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        trend_df = decomp_df[["store_id", "trend"]] if not decomp_df.empty else pd.DataFrame(
            columns=["store_id", "trend"]
        )
        m = rfm_df[["store_id", "monetary"]].merge(trend_df, on="store_id", how="left")
        m["trend"] = m["trend"].fillna(0.0)

        monetary = m["monetary"].astype(float).to_numpy()
        trend = m["trend"].astype(float).to_numpy()
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(monetary > 0, trend / np.where(monetary > 0, monetary, 1.0), 1.0)

        tags = np.where(
            ratio >= VALUE_TAG_GROWTH_RATIO,
            "Growth High Value",
            np.where(ratio >= VALUE_TAG_STABLE_RATIO, "Stable High Value", "Potential High Value"),
        )
        out = pd.DataFrame({"store_id": m["store_id"].to_numpy(), "value_tag": tags})
        return out.reset_index(drop=True)

    # ------------------------------------------------------------ segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        weeks = out["recency"].astype(float) / 7.0
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        t = RFM_THRESHOLDS
        r_score = np.select(
            [weeks <= t["recency_weeks"]["high"], weeks <= t["recency_weeks"]["medium"]],
            [3, 2],
            default=1,
        )
        f_score = np.select(
            [freq >= t["frequency"]["high"], freq >= t["frequency"]["medium"]],
            [3, 2],
            default=1,
        )
        m_score = np.select(
            [mon >= t["monetary"]["high"], mon >= t["monetary"]["medium"]],
            [3, 2],
            default=1,
        )

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = [
            SEGMENT_MAP[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ------------------------------------------------------------ pipeline
    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            self.processed_df = pd.DataFrame(columns=INTEGRATED_COLUMNS + EXTRA_PROCESSED_COLUMNS)
            return self.processed_df.copy()

        integrated["trans_date"] = pd.to_datetime(integrated["trans_date"])
        base = integrated[["store_id", "trans_date", "amount"]]

        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[["store_id", "segment"]]

        result = (
            integrated.merge(rfm, on="store_id", how="left")
            .merge(seg, on="store_id", how="left")
            .merge(tags, on="store_id", how="left")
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
        result = result.reset_index(drop=True)
        self.processed_df = result
        return result.copy()
