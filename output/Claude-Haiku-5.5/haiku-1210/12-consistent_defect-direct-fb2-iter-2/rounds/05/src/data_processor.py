"""Data integration, cleansing, feature engineering, RFM segmentation and
STL-style time-series decomposition for high-value store analytics."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# Industry-style RFM thresholds (configurable).
# Recency is measured in weeks (lower is better), frequency in average
# monthly transactions and monetary in average monthly amount (higher is better).
DEFAULT_RFM_THRESHOLDS = {
    "recency_weeks": {"high": 4, "medium": 12},
    "frequency": {"high": 4, "medium": 2},
    "monetary": {"high": 5000.0, "medium": 1500.0},
}

# (R is high, F is high, M is high) -> segment name
SEGMENT_MAP = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}

VALUE_TAG_GROWTH = "Growth High Value"
VALUE_TAG_STABLE = "Stable High Value"
VALUE_TAG_POTENTIAL = "Potential High Value"
GROWTH_RECENCY_DAYS = 30
STABLE_RECENCY_DAYS = 90

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
PROCESSED_COLUMNS = [
    "biz_id",
    "store_key",
    "store_id",
    "trans_date",
    "amount",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Runs the integration, filtering, cleansing, feature engineering and segmentation pipeline."""

    def __init__(self, rfm_thresholds=None):
        self.rfm_thresholds = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            for dim, cfg in rfm_thresholds.items():
                if dim in self.rfm_thresholds:
                    self.rfm_thresholds[dim].update(cfg)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    @staticmethod
    def _join_key(series):
        """Normalize a join key so that numeric-looking values of different
        types (int, float, str) compare equal."""
        numeric = pd.to_numeric(series, errors="coerce")
        if numeric.notna().all():
            return numeric.astype("int64").astype(str)
        return series.astype(str).str.strip()

    def data_integration(self):
        """Join the loaded tables: sales -> store dimension on store_key, and
        sales -> warehouse information on biz_id. Returns the joined rows
        filtered to high-value stores in the allowed private domains, with all
        columns of the loaded tables."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data must be loaded with load_data() before integration.")

        stores = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(
            subset=["biz_id"]
        ).copy()

        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        if "store_id" in sales.columns:
            # The sales table already carries store_id; the store's duplicate is dropped.
            stores = stores.drop(columns=["store_id"], errors="ignore")

        # Conditional filtering on the store dimension
        a_type = stores["a_value_type"].astype(str).str.strip()
        domain = stores["private_domain_type"].astype(str).str.strip()
        stores = stores[
            a_type.isin(HIGH_VALUE_TYPES) & domain.isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        ]

        # Temporary normalized join keys (removed after merging)
        sales["__sk"] = self._join_key(sales["store_key"])
        stores["__sk"] = self._join_key(stores["store_key"])
        sales["__bk"] = self._join_key(sales["biz_id"])
        warehouse["__bk"] = self._join_key(warehouse["biz_id"])
        warehouse = warehouse.drop(columns=["biz_id"])

        # Join sales with store dimension on store_key
        merged = sales.merge(stores, on="__sk", how="inner", suffixes=("", "_store"))
        # Join with warehouse information on biz_id
        merged = merged.merge(warehouse, on="__bk", how="left")
        merged = merged.drop(columns=["__sk", "__bk"], errors="ignore")

        if "opening_date" in merged.columns:
            merged["opening_date"] = pd.to_datetime(merged["opening_date"], errors="coerce")
        merged = merged.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return merged

    # ------------------------------------------------------------------
    # Conditional filtering
    # ------------------------------------------------------------------
    def filter_high_value(self, df):
        """Retain only stores with a_value_type 'High' and private_domain_type
        'Headquarters Direct' or 'Regional Focus'."""
        if df is None or df.empty:
            return pd.DataFrame(columns=df.columns if df is not None else None)
        data = df.copy()
        a_type = data["a_value_type"].astype(str).str.strip()
        domain = data["private_domain_type"].astype(str).str.strip()
        mask = a_type.isin(HIGH_VALUE_TYPES) & domain.isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        return data[mask].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Cleansing and deduplication
    # ------------------------------------------------------------------
    @staticmethod
    def _fill_brand(series):
        s = series.astype("object")
        blank = s.isna() | (s.astype(str).str.strip() == "")
        return s.where(~blank, DEFAULT_BRAND_NAME)

    def cleanse_data(self, df):
        """Fill missing brands, remove NULL/non-positive amounts, remove
        transactions before store opening, and deduplicate on the composite key."""
        if df is None or df.empty:
            return pd.DataFrame(columns=df.columns if df is not None else None)

        data = df.copy()
        data["brand_name"] = self._fill_brand(data["brand_name"])
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["amount", "trans_date", "store_key"])
        data = data[data["amount"] > 0]

        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")
        data = data[data["trans_date"] >= data["opening_date"]]

        # Keep the latest record for each composite key
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        data = data.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        return data

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency (avg monthly
        transactions), monetary (avg monthly amount)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["recency"] = (now - agg["last_date"]).dt.days.astype(int)
        agg["frequency"] = agg["txn_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Time-series decomposition (STL-style, implemented with numpy/pandas)
    # ------------------------------------------------------------------
    @staticmethod
    def _decompose(values):
        """Additive trend/seasonal/residual decomposition of a monthly series."""
        n = len(values)
        if n < 4:
            trend = values.copy()
            seasonal = np.zeros(n)
            residual = values - trend - seasonal
            return trend, seasonal, residual

        period = 12 if n >= 24 else max(2, n // 2)
        trend = (
            pd.Series(values)
            .rolling(window=period, center=True, min_periods=1)
            .mean()
            .to_numpy(dtype=float)
        )
        detrended = values - trend
        phase = np.arange(n) % period
        phase_means = np.array(
            [
                detrended[phase == k].mean() if np.any(phase == k) else 0.0
                for k in range(period)
            ]
        )
        phase_means = phase_means - phase_means.mean()
        seasonal = phase_means[phase]
        residual = values - trend - seasonal
        return trend, seasonal, residual

    @staticmethod
    def _trend_slope(trend):
        if len(trend) < 2:
            return 0.0
        x = np.arange(len(trend))
        return float(np.polyfit(x, trend, 1)[0])

    def time_series_decomposition(self, df):
        """One row per store: store_id, trend (monthly slope of the trend
        component), seasonal (last seasonal value), residual (last residual)."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            series = group.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").mean().interpolate(limit_direction="both")
            values = monthly.to_numpy(dtype=float)
            if len(values) == 0 or np.isnan(values).all():
                continue
            trend, seasonal, residual = self._decompose(values)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": self._trend_slope(trend),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store: store_id, value_tag."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "recency"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = 0.0
        base["trend"] = base["trend"].fillna(0.0)

        growth = (base["trend"] > 0) & (base["recency"] <= GROWTH_RECENCY_DAYS)
        stable = base["recency"] <= STABLE_RECENCY_DAYS
        base["value_tag"] = np.select(
            [growth, stable],
            [VALUE_TAG_GROWTH, VALUE_TAG_STABLE],
            default=VALUE_TAG_POTENTIAL,
        )
        return base[columns].reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3, 3 = best) and segment."""
        columns = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        result = rfm_df.copy()

        r_cfg = self.rfm_thresholds["recency_weeks"]
        weeks = result["recency"].astype(float) / 7.0
        result["R_score"] = np.select(
            [weeks <= r_cfg["high"], weeks <= r_cfg["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        f_cfg = self.rfm_thresholds["frequency"]
        freq = result["frequency"].astype(float)
        result["F_score"] = np.select(
            [freq >= f_cfg["high"], freq >= f_cfg["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        m_cfg = self.rfm_thresholds["monetary"]
        mon = result["monetary"].astype(float)
        result["M_score"] = np.select(
            [mon >= m_cfg["high"], mon >= m_cfg["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        result["segment"] = [
            SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(result["R_score"], result["F_score"], result["M_score"])
        ]
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Full pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        df = self.data_integration()
        df = self.filter_high_value(df)
        df = self.cleanse_data(df)
        if df.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        df["trans_date"] = pd.to_datetime(df["trans_date"])
        metric_input = df[["store_id", "trans_date", "amount"]]

        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[
            ["store_id", "recency", "frequency", "monetary", "segment"]
        ]

        result = df.merge(seg, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(
            drop=True
        )
        return result

    # ------------------------------------------------------------------
    # Segment statistics
    # ------------------------------------------------------------------
    @staticmethod
    def segment_statistics(processed_df):
        """Store-count and amount-contribution proportions per segment."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(columns=columns)

        total_stores = processed_df["store_id"].nunique()
        total_amount = float(processed_df["amount"].sum())
        grouped = (
            processed_df.groupby("segment")
            .agg(
                store_count=("store_id", "nunique"),
                amount_total=("amount", "sum"),
            )
            .reset_index()
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores
        if total_amount:
            grouped["amount_ratio"] = grouped["amount_total"] / total_amount
        else:
            grouped["amount_ratio"] = 0.0
        grouped = grouped.sort_values("store_count", ascending=False)
        return grouped[columns].reset_index(drop=True)
