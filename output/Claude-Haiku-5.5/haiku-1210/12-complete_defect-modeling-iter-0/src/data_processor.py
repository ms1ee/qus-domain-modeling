"""Data integration, cleansing, feature engineering, RFM segmentation and
STL-based time-series decomposition for high-value store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
UNKNOWN_BRAND = "Unknown Brand"
DETAIL_LINK_TEMPLATE = (
    "https://retail-ops.example.com/detail?store_id={store_id}&trans_date={trans_date}"
)

# Configurable industry thresholds. A dimension scores 3 (high) when it meets the
# "high" threshold, 2 (medium) when it meets the "medium" threshold, otherwise 1.
RECENCY_THRESHOLDS = {"high": 30, "medium": 90}          # days; lower is better
FREQUENCY_THRESHOLDS = {"high": 3.0, "medium": 1.0}      # avg monthly transactions
MONETARY_THRESHOLDS = {"high": 5000.0, "medium": 1000.0}  # avg monthly amount

# Segment mapping keyed by (R is high, F is high, M is high).
SEGMENT_MAP = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (False, False, False): "General Development Customer",
    (True, False, False): "General New Customer",
}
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

STL_PERIOD = 12
INNER_ITERATIONS = 2
TREND_GROWTH_RATIO = 1.05
TREND_DECLINE_RATIO = 0.95

REQUIRED_STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
]
REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "opening_date",
    "a_value_type",
    "trans_date",
    "amount",
    "biz_id",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "R_score",
    "F_score",
    "M_score",
    "segment",
    "value_tag",
    "detail_link",
]


def _odd_at_least(value):
    value = int(value)
    return value if value % 2 == 1 else value + 1


def _loess_smooth(values, window):
    """Local linear (tricube-weighted) smoother used as the STL trend filter."""
    n = len(values)
    half = window // 2
    x = np.arange(n, dtype=float)
    out = np.empty(n, dtype=float)
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        xs = x[lo:hi] - x[i]
        if len(xs) < 2:
            out[i] = values[i]
            continue
        bandwidth = max(i - lo, hi - 1 - i) + 1.0
        weights = (1.0 - (np.abs(xs) / bandwidth) ** 3) ** 3
        sw = np.sqrt(np.clip(weights, 0.0, None))
        design = np.column_stack([np.ones_like(xs), xs]) * sw[:, None]
        target = values[lo:hi] * sw
        beta = np.linalg.lstsq(design, target, rcond=None)[0]
        out[i] = beta[0]
    return out


def _cycle_subseries_seasonal(values, period):
    """Average each cycle-subseries and center the seasonal pattern."""
    idx = np.arange(len(values)) % period
    means = np.array([values[idx == k].mean() for k in range(period)])
    means = means - means.mean()
    return means[idx]


def _stl_components(y, period):
    """Simplified STL decomposition (loess trend + cycle-subseries seasonal).

    Returns the most recent (last) trend, seasonal and residual values.
    """
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n == 1:
        return float(y[0]), 0.0, 0.0

    trend_window = _odd_at_least(period + 1)
    use_seasonal = n >= 2 * period
    seasonal = np.zeros(n)
    trend = _loess_smooth(y, trend_window)
    for _ in range(INNER_ITERATIONS):
        if use_seasonal:
            seasonal = _cycle_subseries_seasonal(y - trend, period)
        trend = _loess_smooth(y - seasonal, trend_window)
    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Runs the cleansing, feature-engineering and segmentation pipeline."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables."""
        self._validate_columns(store_df, REQUIRED_STORE_COLUMNS, "store")
        self._validate_columns(sales_df, REQUIRED_SALES_COLUMNS, "sales")
        self._validate_columns(warehouse_df, REQUIRED_WAREHOUSE_COLUMNS, "warehouse")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    @staticmethod
    def _validate_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} table is None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} table is missing columns: {missing}")

    def _ensure_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Integration and cleansing
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join, cleanse, filter (High Value only) and deduplicate the loaded tables."""
        self._ensure_loaded()

        # Store dimension: fill missing brand names, keep High Value stores only.
        stores = self._store_df.copy()
        brand = stores["brand_name"].astype(object)
        blank = brand.isna() | (brand.astype(str).str.strip() == "")
        stores["brand_name"] = brand.where(~blank, UNKNOWN_BRAND)
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores = stores[stores["a_value_type"] == HIGH_VALUE_TYPE].copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Warehouse table: one record per business group.
        warehouse = self._warehouse_df[WAREHOUSE_COLUMNS].drop_duplicates(subset=["biz_id"])

        # Sales detail: drop NULL amounts/dates and non-positive amounts.
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["trans_date", "amount"])
        sales = sales[sales["amount"] > 0]

        # Link sales <-> stores via store_key, then sales <-> warehouse via biz_id.
        joined = sales.merge(stores, on="store_key", how="inner")
        # Remove transactions earlier than the store opening date.
        joined = joined[joined["trans_date"] >= joined["opening_date"]]
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest
        # record (first row after sorting by trans_date descending).
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        joined = joined.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return joined

    @staticmethod
    def _prepare_sales_frame(df):
        columns = ["store_id", "trans_date", "amount"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)
        data = df[columns].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=columns).reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Compute per-store recency, frequency and monetary metrics.

        recency   : days from the store's last transaction to now (datetime.now()).
        frequency : transactions per month.
        monetary  : total transaction amount per month.
        Month count = (last - first trans_date).days / 30, at least 1.
        """
        columns = ["store_id", "recency", "frequency", "monetary"]
        data = self._prepare_sales_frame(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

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
        recency = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        frequency = (agg["txn_count"] / months).astype(float)
        monetary = (agg["total_amount"] / months).astype(float)

        return pd.DataFrame(
            {
                "store_id": agg["store_id"].values,
                "recency": recency.values,
                "frequency": frequency.values,
                "monetary": monetary.values,
            },
            columns=columns,
        )

    # ------------------------------------------------------------------ #
    # STL time-series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount (STL-style).

        The monthly series is the total transaction amount per calendar month
        (months without sales count as 0). Returns the latest trend, seasonal
        and residual values per store.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        data = self._prepare_sales_frame(df)
        if data.empty:
            return pd.DataFrame(columns=columns)

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
            )
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_components(y, STL_PERIOD)
            rows.append((store_id, trend, seasonal, residual))
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------ #
    # High-value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Create value_tag per store from RFM monetary level and STL trend.

        ratio = latest STL trend / average monthly amount (monetary):
            ratio > 1.05          -> "Growth High Value"
            0.95 <= ratio <= 1.05 -> "Stable High Value"
            otherwise             -> "Potential High Value"
        """
        columns = ["store_id", "value_tag"]
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=columns)

        rfm = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and len(decomp_df) > 0:
            dec = decomp_df[["store_id", "trend"]].drop_duplicates(subset=["store_id"])
        else:
            dec = pd.DataFrame(columns=["store_id", "trend"])
        merged = rfm.merge(dec, on="store_id", how="left")

        monetary = merged["monetary"].astype(float)
        trend = merged["trend"].astype(float).fillna(monetary)
        safe_denominator = monetary.where(monetary > 0, 1.0)
        ratio = np.where(monetary > 0, trend / safe_denominator, 1.0)

        tags = np.select(
            [ratio > TREND_GROWTH_RATIO, ratio >= TREND_DECLINE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame(
            {"store_id": merged["store_id"].values, "value_tag": tags},
            columns=columns,
        )

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-way segment label."""
        out = rfm_df.copy().reset_index(drop=True)
        recency = out["recency"].astype(float)
        frequency = out["frequency"].astype(float)
        monetary = out["monetary"].astype(float)

        out["R_score"] = np.select(
            [recency <= RECENCY_THRESHOLDS["high"], recency <= RECENCY_THRESHOLDS["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        out["F_score"] = np.select(
            [frequency >= FREQUENCY_THRESHOLDS["high"], frequency >= FREQUENCY_THRESHOLDS["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        out["M_score"] = np.select(
            [monetary >= MONETARY_THRESHOLDS["high"], monetary >= MONETARY_THRESHOLDS["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        r_high = out["R_score"].to_numpy() == 3
        f_high = out["F_score"].to_numpy() == 3
        m_high = out["M_score"].to_numpy() == 3
        out["segment"] = [
            SEGMENT_MAP[(bool(r), bool(f), bool(m))]
            for r, f, m in zip(r_high, f_high, m_high)
        ]
        return out

    # ------------------------------------------------------------------ #
    # Segment statistics
    # ------------------------------------------------------------------ #
    @staticmethod
    def segment_statistics(df):
        """Store-count and amount-contribution proportions per segment type.

        Expects columns store_id, segment and amount.
        """
        columns = [
            "segment",
            "store_count",
            "store_count_proportion",
            "amount_total",
            "amount_contribution_proportion",
        ]
        if df is None or len(df) == 0:
            return pd.DataFrame(
                [(s, 0, 0.0, 0.0, 0.0) for s in SEGMENT_NAMES], columns=columns
            )

        store_segments = df.groupby("store_id")["segment"].first()
        store_counts = store_segments.value_counts()
        total_stores = len(store_segments)

        amount_by_segment = df.groupby("segment")["amount"].sum()
        total_amount = float(df["amount"].sum())

        rows = []
        for seg in SEGMENT_NAMES:
            count = int(store_counts.get(seg, 0))
            amount = float(amount_by_segment.get(seg, 0.0))
            rows.append(
                (
                    seg,
                    count,
                    count / total_stores if total_stores else 0.0,
                    amount,
                    amount / total_amount if total_amount else 0.0,
                )
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        joined = self.data_integration()
        if joined.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        result = joined.merge(rfm, on="store_id", how="left")
        result = result.merge(
            segmented[["store_id", "R_score", "F_score", "M_score", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        date_strings = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            DETAIL_LINK_TEMPLATE.format(store_id=sid, trans_date=d)
            for sid, d in zip(result["store_id"], date_strings)
        ]
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result = result.reset_index(drop=True)
        return result[PROCESSED_COLUMNS]
