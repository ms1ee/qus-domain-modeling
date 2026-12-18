"""Data integration, cleansing, feature engineering, RFM segmentation and
the end-to-end processing pipeline for high-value store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE = "High Value"
TARGET_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
DEFAULT_BRAND_NAME = "Unknown Brand"

SEASONAL_PERIOD = 12   # months per seasonal cycle
GROWTH_RATIO = 1.1     # latest trend / average monthly amount >= this -> Growth
STABLE_RATIO = 0.9     # latest trend / average monthly amount >= this -> Stable

# Configurable industry-style RFM thresholds.
#   Recency:   days since last transaction (lower is better)
#   Frequency: average monthly number of transactions (higher is better)
#   Monetary:  average monthly transaction amount (higher is better)
DEFAULT_RFM_THRESHOLDS = {
    "recency_high": 30,
    "recency_mid": 90,
    "frequency_high": 2.0,
    "frequency_mid": 1.0,
    "monetary_high": 2000.0,
    "monetary_mid": 800.0,
}

# Key: (R is high, F is high, M is high) where "high" means score 3.
SEGMENT_NAMES = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Recovery Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Retention Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}
SEGMENT_ORDER = list(SEGMENT_NAMES.values())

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
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_STAT_COLUMNS = [
    "segment_name",
    "store_count",
    "store_count_proportion",
    "amount_contribution_proportion",
]
PROCESSED_COLUMNS = INTEGRATED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _smooth_trend(values):
    """Approximate trend extraction: centred 12-month moving average followed by
    a centred 2-term moving average (classic 2x12 MA style smoothing)."""
    series = pd.Series(np.asarray(values, dtype=float))
    ma = series.rolling(SEASONAL_PERIOD, center=True, min_periods=1).mean()
    ma = ma.rolling(2, center=True, min_periods=1).mean()
    return ma.to_numpy(dtype=float)


def compute_segment_statistics(processed_df):
    """Store-count and amount-contribution proportions for each segment type."""
    if processed_df is None or processed_df.empty:
        return pd.DataFrame(columns=SEGMENT_STAT_COLUMNS)

    stores = processed_df[["store_id", "segment"]].drop_duplicates("store_id")
    counts = stores.groupby("segment")["store_id"].nunique()
    amounts = processed_df.groupby("segment")["amount"].sum()

    counts = counts.reindex(SEGMENT_ORDER, fill_value=0).astype(int)
    amounts = amounts.reindex(SEGMENT_ORDER, fill_value=0.0).astype(float)

    total_stores = int(counts.sum())
    total_amount = float(amounts.sum())
    store_prop = counts / total_stores if total_stores else counts * 0.0
    amount_prop = amounts / total_amount if total_amount else amounts * 0.0

    return pd.DataFrame(
        {
            "segment_name": SEGMENT_ORDER,
            "store_count": counts.to_numpy(),
            "store_count_proportion": store_prop.to_numpy(dtype=float),
            "amount_contribution_proportion": amount_prop.to_numpy(dtype=float),
        },
        columns=SEGMENT_STAT_COLUMNS,
    )


class DataProcessor:
    """Loads simulated tables and runs the cleansing / analytics pipeline."""

    def __init__(self, rfm_thresholds=None):
        self.thresholds = dict(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self.thresholds.update(rfm_thresholds)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self._processed = None

    # ----------------------------------------------------------- loading
    def load_data(self, store_df, sales_df, warehouse_df):
        required = {
            "store": (store_df, [
                "store_key", "store_id", "brand_name", "org_path",
                "private_domain_type", "a_value_type", "opening_date",
            ]),
            "sales": (sales_df, ["trans_date", "store_key", "amount", "biz_id"]),
            "warehouse": (warehouse_df, ["biz_id", "git_repo"]),
        }
        for name, (frame, cols) in required.items():
            if frame is None:
                raise ValueError(f"{name} table is None")
            missing = [c for c in cols if c not in frame.columns]
            if missing:
                raise ValueError(f"{name} table is missing columns: {missing}")

        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self._processed = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------- integration & cleansing
    def data_integration(self):
        """Cleanse, filter, deduplicate and join the loaded tables."""
        self._check_loaded()

        # Store dimension: fill missing brand, filter High Value + domain types.
        stores = self.store_df.copy()
        brand = stores["brand_name"].fillna("").astype(str).str.strip()
        brand = brand.mask(brand == "", DEFAULT_BRAND_NAME)
        stores["brand_name"] = brand
        stores["store_key"] = stores["store_key"].astype(str)
        stores["store_id"] = stores["store_id"].astype(str)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores["private_domain_type"] = stores["private_domain_type"].astype(str).str.strip()
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE)
            & (stores["private_domain_type"].isin(TARGET_PRIVATE_DOMAIN_TYPES))
        ]
        stores = stores.drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: missing values and typing.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["store_key"] = sales["store_key"].astype(str)
        sales["biz_id"] = sales["biz_id"].astype(str)
        sales = sales.dropna(subset=["amount", "trans_date"])
        # store_id is taken from the store dimension table after the join.
        sales = sales.drop(columns=["store_id"], errors="ignore")

        # Link sales to filtered stores via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")

        # Outlier filtering: non-positive amounts and pre-opening transactions.
        merged = merged[
            (merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])
        ]

        # Deduplication on composite key, keeping the latest record
        # (sorted by trans_date descending, keep the first row).
        merged = merged.sort_values("trans_date", ascending=False)
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )

        # Link sales with the warehouse information table via biz_id.
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].copy()
        warehouse["biz_id"] = warehouse["biz_id"].astype(str)
        warehouse = warehouse.drop_duplicates(subset=["biz_id"], keep="first")
        result = merged.merge(warehouse, on="biz_id", how="inner")

        result = result.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        return result[INTEGRATED_COLUMNS]

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _prepare_transactions(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["store_id"] = data["store_id"].astype(str)
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        return data

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=RFM_COLUMNS)
        data = self._prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = datetime.now()
        rows = []
        for store_id, group in data.groupby("store_id"):
            first_date = group["trans_date"].min()
            last_date = group["trans_date"].max()
            recency = max(int((now - last_date).days), 0)
            months = max((last_date - first_date).days / 30.0, 1.0)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=RFM_COLUMNS)

    # ---------------------------------------------------- time-series (STL)
    @staticmethod
    def _stl_components(values, months):
        """Return (trend, seasonal, residual) of the last observation.

        A pure numpy/pandas STL-style decomposition (statsmodels is not
        available): iterative seasonal-by-calendar-month estimation with a
        moving-average trend, falling back to a linear trend for short series.
        """
        y = np.asarray(values, dtype=float)
        n = y.size
        if n == 0:
            return 0.0, 0.0, 0.0
        if n == 1:
            return float(y[0]), 0.0, 0.0

        if n < 2 * SEASONAL_PERIOD:
            x = np.arange(n, dtype=float)
            slope, intercept = np.polyfit(x, y, 1)
            trend = slope * x + intercept
            seasonal = np.zeros(n, dtype=float)
        else:
            trend = _smooth_trend(y)
            seasonal = np.zeros(n, dtype=float)
            for _ in range(2):
                detrended = y - trend
                profile = pd.Series(detrended).groupby(months).mean()
                profile = profile - profile.mean()
                seasonal = pd.Series(months).map(profile).to_numpy(dtype=float)
                seasonal = np.nan_to_num(seasonal, nan=0.0)
                trend = _smooth_trend(y - seasonal)

        residual = y - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual.

        The decomposed series is the store's monthly transaction amount total.
        Components are reported for the most recent month.
        """
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = self._prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data["month"] = data["trans_date"].dt.to_period("M")
        monthly = data.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level="store_id"):
            series = series.droplevel("store_id")
            series.index = pd.PeriodIndex(series.index, freq="M")
            series = series.sort_index()
            full_index = pd.period_range(series.index.min(), series.index.max(), freq="M")
            series = series.reindex(full_index, fill_value=0.0)
            months = np.array([p.month for p in full_index], dtype=int)
            trend, seasonal, residual = self._stl_components(series.to_numpy(), months)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ----------------------------------------------------------- value tags
    @staticmethod
    def _tag_for_ratio(ratio):
        if ratio >= GROWTH_RATIO:
            return "Growth High Value"
        if ratio >= STABLE_RATIO:
            return "Stable High Value"
        return "Potential High Value"

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store: store_id, value_tag.

        The ratio of the latest STL trend value to the store's average monthly
        amount decides the tag (growth, stable, or potential).
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]].copy()
        else:
            trend_df = pd.DataFrame(
                {"store_id": pd.Series(dtype=object), "trend": pd.Series(dtype=float)}
            )
        merged = base.merge(trend_df, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(merged["monetary"])

        tags = []
        for monetary, trend in zip(merged["monetary"], merged["trend"]):
            ratio = (float(trend) / float(monetary)) if float(monetary) > 0 else 0.0
            tags.append(self._tag_for_ratio(ratio))
        merged["value_tag"] = tags
        return merged[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------- RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        t = self.thresholds
        out = rfm_df.copy()
        recency = out["recency"].astype(float).to_numpy()
        frequency = out["frequency"].astype(float).to_numpy()
        monetary = out["monetary"].astype(float).to_numpy()

        r_score = np.select(
            [recency <= t["recency_high"], recency <= t["recency_mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        f_score = np.select(
            [frequency >= t["frequency_high"], frequency >= t["frequency_mid"]],
            [3, 2],
            default=1,
        ).astype(int)
        m_score = np.select(
            [monetary >= t["monetary_high"], monetary >= t["monetary_mid"]],
            [3, 2],
            default=1,
        ).astype(int)

        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score
        out["segment"] = [
            SEGMENT_NAMES[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out

    # ----------------------------------------------------------- statistics
    def segment_statistics(self, processed_df=None):
        """Store-count and amount-contribution proportions per segment type."""
        data = self._processed if processed_df is None else processed_df
        return compute_segment_statistics(data)

    # -------------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            empty = pd.DataFrame(columns=PROCESSED_COLUMNS)
            empty["trans_date"] = pd.to_datetime(empty["trans_date"])
            self._processed = empty
            return empty

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result[PROCESSED_COLUMNS].reset_index(drop=True)
        self._processed = result
        return result
