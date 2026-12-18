"""Data integration, cleansing, feature engineering and RFM segmentation.

Pipeline:
  load_data -> data_integration (join, filter, cleanse, deduplicate)
            -> calculate_rfm_metrics / time_series_decomposition
            -> rfm_segmentation / generate_value_tags
            -> process_all (one row per transaction with all labels)

Note: statsmodels is not available (only pandas and numpy are allowed), so the
STL decomposition is implemented here as a simplified STL-style procedure
(cycle-subseries seasonal smoothing plus centred moving-average trend, iterated
twice) built on numpy and pandas.
"""

from datetime import datetime

import numpy as np
import pandas as pd

TARGET_A_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_GIT_REPO = "UNKNOWN_REPO"
ACTIVE_RECENCY_DAYS = 180
MIN_MONTHS = 1
STL_MAX_PERIOD = 12

# Configurable industry-style thresholds.
#  recency (days since last transaction): <= high -> 3, <= medium -> 2, else 1
#  frequency (avg monthly transactions):  >= high -> 3, >= medium -> 2, else 1
#  monetary  (avg monthly amount):        >= high -> 3, >= medium -> 2, else 1
RFM_THRESHOLDS = {
    "recency_days": {"high": 30, "medium": 90},
    "frequency": {"high": 3.0, "medium": 1.5},
    "monetary": {"high": 5000.0, "medium": 1000.0},
}

# Keys: (R is high, F is high, M is high)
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

VALUE_TAG_GROWTH = "Growth High Value"
VALUE_TAG_STABLE = "Stable High Value"
VALUE_TAG_POTENTIAL = "Potential High Value"

DETAIL_LINK_TEMPLATE = "repo://{git_repo}/detail?store_id={store_id}&date={trans_date}"

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "biz_id",
    "trans_date",
    "amount",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _stl_last_components(values):
    """Simplified STL-style decomposition; returns the last trend, seasonal and residual values."""
    y = np.asarray(values, dtype=float)
    n = y.size
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 4:
        level = float(np.mean(y))
        return level, 0.0, float(y[-1] - level)

    period = max(2, min(STL_MAX_PERIOD, n // 2))
    window = period if period % 2 == 1 else period + 1

    trend = np.full(n, float(np.mean(y)))
    seasonal = np.zeros(n)
    for _ in range(2):
        detrended = y - trend
        raw = np.zeros(n)
        for phase in range(period):
            idx = np.arange(phase, n, period)
            raw[idx] = detrended[idx].mean()
        seasonal = raw - raw.mean()
        deseasoned = y - seasonal
        trend = (
            pd.Series(deseasoned)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Integrates, cleanses and analyses the high-value store data."""

    def __init__(self):
        self.store_df = pd.DataFrame()
        self.sales_df = pd.DataFrame()
        self.warehouse_df = pd.DataFrame()
        self._integrated = None
        self._processed = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    @staticmethod
    def _copy_or_empty(df):
        return df.copy() if df is not None else pd.DataFrame()

    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = self._copy_or_empty(store_df)
        self.sales_df = self._copy_or_empty(sales_df)
        self.warehouse_df = self._copy_or_empty(warehouse_df)
        self._integrated = None
        self._processed = None

    # ------------------------------------------------------------------ #
    # Integration and cleansing
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        if self._integrated is None:
            self._integrated = self._build_integrated()
        return self._integrated.copy()

    def _build_integrated(self):
        if self.store_df.empty or self.sales_df.empty:
            return pd.DataFrame()

        # Store dimension: fill brand names and keep only target high-value stores.
        store = self.store_df.copy()
        if "brand_name" not in store.columns:
            store["brand_name"] = np.nan
        store["brand_name"] = store["brand_name"].replace("", np.nan).fillna(DEFAULT_BRAND_NAME)
        if "opening_date" in store.columns:
            store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        else:
            store["opening_date"] = pd.NaT

        keep = (
            store["a_value_type"].astype(str).str.strip() == TARGET_A_VALUE_TYPE
        ) & store["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        store = store.loc[keep]
        if store.empty:
            return pd.DataFrame()

        # Sales detail: remove NULL amounts, invalid dates and non-positive amounts.
        sales = self.sales_df.copy()
        sales = sales.drop(columns=["store_id"], errors="ignore")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key"])
        sales = sales[sales["amount"] > 0]

        # Link sales to stores via store_key.
        joined = sales.merge(store, on="store_key", how="inner")
        if joined.empty:
            return pd.DataFrame()

        # Outlier filter: transactions before the store opening date.
        opening = joined["opening_date"]
        joined = joined[opening.isna() | (joined["trans_date"] >= opening)]

        # Link to warehouse information via biz_id.
        if self.warehouse_df.empty or "biz_id" not in self.warehouse_df.columns:
            wh = pd.DataFrame(columns=["biz_id", "git_repo"])
        else:
            wh = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates("biz_id")
        joined = joined.merge(wh, on="biz_id", how="left")
        joined["git_repo"] = joined["git_repo"].fillna(DEFAULT_GIT_REPO)

        # Deduplicate on (biz_id, trans_date, store_id), keeping the latest record.
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        joined = joined.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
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

        recency = (now - agg["last_date"]).dt.days.clip(lower=0)
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=MIN_MONTHS)

        agg["recency"] = recency.astype(int)
        agg["frequency"] = agg["txn_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[RFM_COLUMNS].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL-style decomposition of each store's monthly average amount.

        One row per store: store_id, trend, seasonal, residual (latest component values).
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            series = group.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").mean()
            monthly = monthly.interpolate(limit_direction="both")
            trend, seasonal, residual = _stl_last_components(monthly.to_numpy(dtype=float))
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------ #
    # Segmentation and labels
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy()
        t = RFM_THRESHOLDS

        r = out["recency"].astype(float).to_numpy()
        f = out["frequency"].astype(float).to_numpy()
        m = out["monetary"].astype(float).to_numpy()

        r_score = np.where(
            r <= t["recency_days"]["high"],
            3,
            np.where(r <= t["recency_days"]["medium"], 2, 1),
        )
        f_score = np.where(
            f >= t["frequency"]["high"],
            3,
            np.where(f >= t["frequency"]["medium"], 2, 1),
        )
        m_score = np.where(
            m >= t["monetary"]["high"],
            3,
            np.where(m >= t["monetary"]["medium"], 2, 1),
        )

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = [
            SEGMENT_NAMES[(bool(rs == 3), bool(fs == 3), bool(ms == 3))]
            for rs, fs, ms in zip(r_score, f_score, m_score)
        ]
        return out.reset_index(drop=True)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag derived from RFM metrics and the STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "recency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty and "trend" in decomp_df.columns:
            trend = decomp_df[["store_id", "trend"]].drop_duplicates("store_id")
            base = base.merge(trend, on="store_id", how="left")
        else:
            base["trend"] = np.nan

        base["monetary"] = pd.to_numeric(base["monetary"], errors="coerce")
        base["trend"] = pd.to_numeric(base["trend"], errors="coerce").fillna(base["monetary"])

        active = base["recency"].astype(float) <= ACTIVE_RECENCY_DAYS
        growth = base["trend"] >= base["monetary"]
        base["value_tag"] = np.select(
            [active & growth, active],
            [VALUE_TAG_GROWTH, VALUE_TAG_STABLE],
            default=VALUE_TAG_POTENTIAL,
        )
        return base[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Full pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            self._processed = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self._processed.copy()

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        rfm_seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm_seg, decomp)

        result = integrated.merge(
            rfm_seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            DETAIL_LINK_TEMPLATE.format(
                git_repo=repo,
                store_id=sid,
                trans_date=dt.strftime("%Y-%m-%d"),
            )
            for repo, sid, dt in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        self._processed = result.reset_index(drop=True)
        return self._processed.copy()
