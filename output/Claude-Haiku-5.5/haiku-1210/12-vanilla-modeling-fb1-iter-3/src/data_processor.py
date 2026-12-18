"""Data cleansing, feature engineering, RFM segmentation and pipeline orchestration."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPE = "High Value"
ALLOWED_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
DEFAULT_BRAND = "Unknown Brand"
DETAIL_LINK_TEMPLATE = "repo://{git_repo}/detail?store_id={store_id}&date={trans_date}"

STORE_REQUIRED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
SALES_REQUIRED_COLUMNS = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
WAREHOUSE_REQUIRED_COLUMNS = ["biz_id", "git_repo"]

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
    "segment",
    "store_count",
    "store_count_proportion",
    "amount_total",
    "amount_contribution_proportion",
]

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

# Configurable RFM thresholds (industry-style fixed cut-offs).
#  Recency (days since last transaction): lower is better -> score 3 if <= high.
#  Frequency (avg monthly transactions): higher is better -> score 3 if >= high.
#  Monetary (avg monthly transaction amount): higher is better -> score 3 if >= high.
RFM_THRESHOLDS = {
    "recency": {"high": 30, "medium": 90},
    "frequency": {"high": 0.5, "medium": 0.25},
    "monetary": {"high": 2000.0, "medium": 1000.0},
}

# Keyed by (R is high, F is high, M is high); only score 3 counts as high.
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


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    RFM_THRESHOLDS = RFM_THRESHOLDS
    SEGMENT_MAP = SEGMENT_MAP
    STL_PERIOD = 12
    STL_INNER_ITER = 3

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._integrated_df = None
        self._processed_df = None

    # ----------------------------------------------------------- loading
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables (copies are kept internally)."""
        self._store_df = store_df.copy() if store_df is not None else None
        self._sales_df = sales_df.copy() if sales_df is not None else None
        self._warehouse_df = warehouse_df.copy() if warehouse_df is not None else None
        self._integrated_df = None
        self._processed_df = None

    def _ensure_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("Data must be loaded with load_data() before processing.")
        _check_columns(self._store_df, STORE_REQUIRED_COLUMNS, "store")
        _check_columns(self._sales_df, SALES_REQUIRED_COLUMNS, "sales")
        _check_columns(self._warehouse_df, WAREHOUSE_REQUIRED_COLUMNS, "warehouse")

    # ------------------------------------------------- integration & cleansing
    def data_integration(self):
        """Cleanse, filter, deduplicate and join the loaded tables.

        Returns the joined rows (one row per valid sales transaction) with all
        their columns.
        """
        self._ensure_loaded()

        # Store dimension: fill missing brand names, convert dates, filter.
        stores = self._store_df.copy()
        brand = stores["brand_name"]
        blank_brand = brand.isna() | brand.astype(str).str.strip().eq("")
        stores["brand_name"] = brand.mask(blank_brand, DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        ]
        stores = stores.drop_duplicates(subset=["store_key"])
        if stores.empty:
            return self._empty_integrated()

        # Sales detail: remove NULL amounts, parse dates, restrict to eligible stores.
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["store_key"].isin(stores["store_key"])]

        # Outlier filtering: amount must be > 0 and transaction after opening date.
        sales = sales.merge(stores[["store_key", "opening_date"]], on="store_key", how="inner")
        sales = sales[(sales["amount"] > 0) & (sales["trans_date"] >= sales["opening_date"])]
        sales = sales.drop(columns=["opening_date"])

        # Deduplication on biz_id + trans_date + store_id, keeping the latest
        # record (sorted by trans_date descending, first row kept).
        sales = sales.sort_values("trans_date", ascending=False, kind="mergesort")
        sales = sales.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Join with the store dimension via store_key.
        store_cols = stores.drop(columns=["store_id"])
        merged = sales.merge(store_cols, on="store_key", how="inner")

        # Join with warehouse information via biz_id.
        warehouse = self._warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        if merged.empty:
            return self._empty_integrated()

        merged = merged.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        merged = merged[INTEGRATED_COLUMNS]
        self._integrated_df = merged
        return merged.copy()

    def _empty_integrated(self):
        df = pd.DataFrame(columns=INTEGRATED_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        df["opening_date"] = pd.to_datetime(df["opening_date"])
        df["amount"] = pd.to_numeric(df["amount"])
        return df

    # ------------------------------------------------------------- RFM metrics
    def calculate_rfm_metrics(self, df):
        """Compute per-store recency (days), average monthly frequency and monetary.

        df columns: store_id, trans_date, amount (one row per transaction).
        Returns one row per store: store_id, recency, frequency, monetary.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = datetime.now()
        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["tx_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[RFM_COLUMNS].reset_index(drop=True)

    # --------------------------------------------------- time series decomposition
    def time_series_decomposition(self, df):
        """Decompose each store's monthly average transaction amount.

        Uses a self-contained STL-style decomposition (iterated moving-average
        trend smoothing and periodic seasonal averaging, period 12). The output
        per store is:
          trend    - net change of the trend component over the observed period
          seasonal - latest seasonal component value
          residual - latest residual component value
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"].sort_index().resample("MS").mean()
            )
            y = monthly.interpolate(limit_direction="both").fillna(0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(y)
            trend_change = float(trend[-1] - trend[0]) if len(trend) > 1 else 0.0
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend_change,
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def _stl_decompose(self, y):
        """Simplified STL decomposition returning (trend, seasonal, residual) arrays."""
        n = len(y)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty
        if n < 2:
            zeros = np.zeros(n)
            return y.copy(), zeros, zeros.copy()

        period = self.STL_PERIOD
        use_seasonal = n >= 2 * period
        window = min(period, n)

        trend = np.zeros(n)
        seasonal = np.zeros(n)
        residual = np.zeros(n)
        for _ in range(self.STL_INNER_ITER):
            deseasonalized = y - seasonal
            trend = (
                pd.Series(deseasonalized)
                .rolling(window=window, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
            detrended = y - trend
            if use_seasonal:
                positions = np.arange(n) % period
                position_means = np.array(
                    [detrended[positions == k].mean() for k in range(period)]
                )
                position_means = position_means - position_means.mean()
                seasonal = position_means[positions]
            residual = y - trend - seasonal
        return trend, seasonal, residual

    # ---------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Generate value_tag per store from RFM metrics and STL trend.

        - trend > 0                       -> "Growth High Value"
        - trend <= 0 and monetary >= median -> "Stable High Value"
        - otherwise                       -> "Potential High Value"
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        decomp_part = (
            decomp_df[["store_id", "trend"]]
            if decomp_df is not None and not decomp_df.empty
            else pd.DataFrame(columns=["store_id", "trend"])
        )
        merged = rfm_df[["store_id", "monetary"]].merge(decomp_part, on="store_id", how="left")
        trend = pd.to_numeric(merged["trend"], errors="coerce").fillna(0.0)
        median_monetary = merged["monetary"].median()

        conditions = [trend > 0, merged["monetary"] >= median_monetary]
        choices = ["Growth High Value", "Stable High Value"]
        merged["value_tag"] = np.select(conditions, choices, default="Potential High Value")
        return merged[TAG_COLUMNS].reset_index(drop=True)

    # --------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-type segment column."""
        result = rfm_df.copy() if rfm_df is not None else pd.DataFrame(columns=RFM_COLUMNS)
        if result.empty:
            for col in ["R_score", "F_score", "M_score"]:
                result[col] = pd.Series(dtype=int)
            result["segment"] = pd.Series(dtype=object)
            return result

        recency = pd.to_numeric(result["recency"], errors="coerce").fillna(np.inf)
        frequency = pd.to_numeric(result["frequency"], errors="coerce").fillna(0.0)
        monetary = pd.to_numeric(result["monetary"], errors="coerce").fillna(0.0)

        r_t = self.RFM_THRESHOLDS["recency"]
        f_t = self.RFM_THRESHOLDS["frequency"]
        m_t = self.RFM_THRESHOLDS["monetary"]

        result["R_score"] = np.select(
            [recency <= r_t["high"], recency <= r_t["medium"]], [3, 2], default=1
        ).astype(int)
        result["F_score"] = np.select(
            [frequency >= f_t["high"], frequency >= f_t["medium"]], [3, 2], default=1
        ).astype(int)
        result["M_score"] = np.select(
            [monetary >= m_t["high"], monetary >= m_t["medium"]], [3, 2], default=1
        ).astype(int)

        segments = []
        for r, f, m in zip(result["R_score"], result["F_score"], result["M_score"]):
            key = (bool(r == 3), bool(f == 3), bool(m == 3))
            segments.append(self.SEGMENT_MAP[key])
        result["segment"] = segments
        return result

    def segment_statistics(self, df):
        """Store count and transaction amount proportions for each segment type.

        df: processed data (one row per transaction, with store_id, segment, amount).
        """
        if df is None or df.empty or "segment" not in df.columns:
            return pd.DataFrame(columns=SEGMENT_STAT_COLUMNS)

        stores = df.drop_duplicates(subset=["store_id"])[["store_id", "segment"]]
        store_counts = stores.groupby("segment")["store_id"].size()
        amounts = df.groupby("segment")["amount"].sum()

        store_counts = store_counts.reindex(SEGMENT_NAMES, fill_value=0).astype(int)
        amounts = amounts.reindex(SEGMENT_NAMES, fill_value=0.0).astype(float)

        total_stores = store_counts.sum()
        total_amount = amounts.sum()

        result = pd.DataFrame(
            {
                "segment": SEGMENT_NAMES,
                "store_count": store_counts.values,
                "store_count_proportion": (
                    store_counts.values / total_stores if total_stores else 0.0
                ),
                "amount_total": amounts.values,
                "amount_contribution_proportion": (
                    amounts.values / total_amount if total_amount else 0.0
                ),
            },
            columns=SEGMENT_STAT_COLUMNS,
        )
        return result

    # --------------------------------------------------------- pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            self._processed_df = self._empty_processed()
            return self._processed_df.copy()

        rfm_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        store_info = (
            rfm.merge(segmented[["store_id", "segment"]], on="store_id", how="left")
            .merge(tags, on="store_id", how="left")
        )

        result = integrated.merge(
            store_info[["store_id", "recency", "frequency", "monetary", "segment", "value_tag"]],
            on="store_id",
            how="left",
        )
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            DETAIL_LINK_TEMPLATE.format(
                git_repo=repo, store_id=sid, trans_date=ts.strftime("%Y-%m-%d")
            )
            for repo, sid, ts in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        result = result[PROCESSED_COLUMNS].sort_values(
            ["biz_id", "trans_date", "store_id"]
        ).reset_index(drop=True)
        self._processed_df = result
        return result.copy()

    def _empty_processed(self):
        df = pd.DataFrame(columns=PROCESSED_COLUMNS)
        df["trans_date"] = pd.to_datetime(df["trans_date"])
        return df


def _check_columns(df, required, name):
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{name} table is missing required columns: {missing}")
