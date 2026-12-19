"""Data integration, cleansing, feature engineering and RFM segmentation."""

import copy
from datetime import datetime
from urllib.parse import quote

import numpy as np
import pandas as pd


HIGH_VALUE_TYPE = "High Value"
UNKNOWN_BRAND = "Unknown Brand"
UNKNOWN_WAREHOUSE = "unknown-warehouse"

# Industry-style configurable thresholds.
#   recency (days since last transaction): <= high -> 3, <= medium -> 2, otherwise 1 (lower is better)
#   frequency (avg monthly transactions):   >= high -> 3, >= medium -> 2, otherwise 1
#   monetary (avg monthly amount):          >= high -> 3, >= medium -> 2, otherwise 1
DEFAULT_RFM_THRESHOLDS = {
    "recency": {"high": 90, "medium": 180},
    "frequency": {"high": 4.0, "medium": 2.0},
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
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}

REQUIRED_STORE_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
]
REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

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


def _score_lower_better(values, high, medium):
    values = np.asarray(values, dtype=float)
    return np.where(values <= high, 3, np.where(values <= medium, 2, 1))


def _score_higher_better(values, high, medium):
    values = np.asarray(values, dtype=float)
    return np.where(values >= high, 3, np.where(values >= medium, 2, 1))


class DataProcessor:
    """Integrates the loaded tables and runs the analytics pipeline."""

    def __init__(
        self,
        relevant_domain_types=None,
        rfm_thresholds=None,
        growth_ratio=1.05,
        stable_ratio=0.95,
    ):
        # None means no private-domain restriction: every high-value store is retained.
        # Pass an explicit list to restrict to specific private domain types.
        if relevant_domain_types is None:
            self.relevant_domain_types = None
        else:
            self.relevant_domain_types = list(relevant_domain_types)

        self.rfm_thresholds = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            for dimension, values in rfm_thresholds.items():
                self.rfm_thresholds.setdefault(dimension, {}).update(values)

        self.growth_ratio = float(growth_ratio)
        self.stable_ratio = float(stable_ratio)

        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        """Store copies of the three source tables after validating their columns."""
        checks = [
            ("store_df", store_df, REQUIRED_STORE_COLUMNS),
            ("sales_df", sales_df, REQUIRED_SALES_COLUMNS),
            ("warehouse_df", warehouse_df, REQUIRED_WAREHOUSE_COLUMNS),
        ]
        for name, df, required in checks:
            if df is None:
                raise ValueError(f"{name} must not be None")
            missing = [col for col in required if col not in df.columns]
            if missing:
                raise ValueError(f"{name} is missing columns: {missing}")

        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    def _clean_store_table(self):
        df = self.store_df.copy()
        df["brand_name"] = df["brand_name"].apply(
            lambda v: UNKNOWN_BRAND if pd.isna(v) or str(v).strip() == "" else v
        )
        df["opening_date"] = pd.to_datetime(df["opening_date"], errors="coerce")
        df = df.drop_duplicates(subset=["store_key"], keep="first")
        return df

    def _clean_sales_table(self):
        df = self.sales_df.copy()
        df["trans_date"] = pd.to_datetime(df["trans_date"], errors="coerce")
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        df = df.dropna(subset=["trans_date", "amount"])
        return df

    def _deduplicate(self, df):
        """Keep one row per (biz_id, trans_date, store_id), preferring the latest trans_date."""
        if df.empty:
            return df
        ordered = df.sort_values("trans_date", ascending=False, kind="mergesort")
        return ordered.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )

    def data_integration(self):
        """Clean, join and filter the loaded tables; returns all joined columns."""
        self._check_loaded()

        stores = self._clean_store_table()
        stores = stores[stores["a_value_type"] == HIGH_VALUE_TYPE]
        if self.relevant_domain_types is not None:
            stores = stores[stores["private_domain_type"].isin(self.relevant_domain_types)]

        sales = self._clean_sales_table()

        # Link store dimension and sales detail via store_key.
        joined = sales.merge(stores, on="store_key", how="inner")

        # Outlier filtering: non-positive amounts or transactions before opening.
        joined = joined[
            (joined["amount"] > 0) & (joined["trans_date"] >= joined["opening_date"])
        ]

        # Link sales detail with warehouse information via biz_id. Left join keeps
        # every store-linked transaction even if its warehouse entry is missing.
        warehouses = self.warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")
        joined = joined.merge(warehouses, on="biz_id", how="left")

        joined = self._deduplicate(joined)
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    @staticmethod
    def _prepare_amount_frame(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["store_id", "trans_date", "amount"])
        return data.sort_values(["store_id", "trans_date"]).reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        """Return one row per store with recency (days), frequency and monetary."""
        data = self._prepare_amount_frame(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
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

        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)
        frequency = agg["tx_count"].astype(float) / months
        monetary = agg["total_amount"].astype(float) / months

        return pd.DataFrame(
            {
                "store_id": agg["store_id"].values,
                "recency": recency.values,
                "frequency": frequency.values,
                "monetary": monetary.values,
            },
            columns=RFM_COLUMNS,
        )

    @staticmethod
    def _decompose_monthly(values, month_numbers, period=12):
        """STL-style decomposition using only numpy/pandas.

        Trend: centered moving average. Seasonal: mean detrended value per calendar
        month (only when at least two full periods exist). Residual: remainder.
        Returns the latest (trend, seasonal, residual) values.
        """
        n = len(values)
        if n == 0:
            return 0.0, 0.0, 0.0
        if n == 1:
            return float(values[0]), 0.0, 0.0

        window = period if n >= 2 * period else 3
        trend = (
            pd.Series(values)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy(dtype=float)
        )
        detrended = values - trend

        if n >= 2 * period:
            month_mean = pd.Series(detrended).groupby(month_numbers).mean()
            month_mean = month_mean - month_mean.mean()
            seasonal = (
                pd.Series(month_numbers).map(month_mean).to_numpy(dtype=float)
            )
            seasonal = np.nan_to_num(seasonal, nan=0.0)
        else:
            seasonal = np.zeros(n)

        residual = values - trend - seasonal
        return float(trend[-1]), float(seasonal[-1]), float(residual[-1])

    def time_series_decomposition(self, df):
        """Decompose each store's average monthly transaction amount.

        Returns one row per store with trend, seasonal and residual components.
        """
        data = self._prepare_amount_frame(df)
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        records = []
        for store_id, group in data.groupby("store_id", sort=True):
            monthly = (
                group.set_index("trans_date")["amount"].resample("MS").mean()
            )
            monthly = monthly.interpolate(limit_direction="both").fillna(0.0)
            values = monthly.to_numpy(dtype=float)
            month_numbers = monthly.index.month.to_numpy()
            trend, seasonal, residual = self._decompose_monthly(values, month_numbers)
            records.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(records, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Generate value_tag per store by comparing STL trend with average ticket size.

        Average ticket = monetary / frequency (amount per transaction), which is the same
        unit as the STL trend of average monthly transaction amounts.
        """
        if rfm_df is None or decomp_df is None or rfm_df.empty or decomp_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        merged = rfm_df[["store_id", "frequency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        frequency = merged["frequency"].astype(float).replace(0, np.nan)
        avg_ticket = merged["monetary"].astype(float) / frequency
        ratio = merged["trend"].astype(float) / avg_ticket
        ratio = ratio.replace([np.inf, -np.inf], np.nan).fillna(0.0)

        tags = np.select(
            [ratio >= self.growth_ratio, ratio >= self.stable_ratio],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-type segment column."""
        result = rfm_df.copy()
        if result.empty:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                result[col] = pd.Series(dtype=object)
            return result

        t = self.rfm_thresholds
        r_score = _score_lower_better(
            result["recency"], t["recency"]["high"], t["recency"]["medium"]
        )
        f_score = _score_higher_better(
            result["frequency"], t["frequency"]["high"], t["frequency"]["medium"]
        )
        m_score = _score_higher_better(
            result["monetary"], t["monetary"]["high"], t["monetary"]["medium"]
        )

        result["R_score"] = r_score.astype(int)
        result["F_score"] = f_score.astype(int)
        result["M_score"] = m_score.astype(int)
        result["segment"] = [
            SEGMENT_NAMES[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return result

    @staticmethod
    def build_detail_link(git_repo, store_key, store_id, trans_date):
        """Repository URI for the warehouse, the store and the transaction date.

        - Warehouse: git_repo; a missing value falls back to UNKNOWN_WAREHOUSE. Values
          that already contain a scheme or are SSH-style ('git@') are used as the base;
          otherwise they are prefixed with 'git://'. A trailing '.git' is removed.
        - Store: store_key (primary key) in the path, store_id as a query parameter.
        - Date: trans_date written as YYYY-MM-DD.
        """
        if git_repo is None or (isinstance(git_repo, float) and np.isnan(git_repo)):
            repo = UNKNOWN_WAREHOUSE
        else:
            repo = str(git_repo).strip().rstrip("/")
        if repo.endswith(".git"):
            repo = repo[: -len(".git")]
        if "://" not in repo and not repo.startswith("git@"):
            repo = f"git://{repo}"

        date_text = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
        store_key_text = quote(str(store_key), safe="")
        store_id_text = quote(str(store_id), safe="")
        return (
            f"{repo}/stores/{store_key_text}/transactions/{date_text}"
            f"?store_id={store_id_text}"
        )

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        joined = self.data_integration()
        if joined.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        metric_input = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        result = joined.merge(
            rfm[["store_id", "recency", "frequency", "monetary"]],
            on="store_id",
            how="left",
        )
        result = result.merge(segmented[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self.build_detail_link(repo, store_key, store_id, date)
            for repo, store_key, store_id, date in zip(
                result["git_repo"],
                result["store_key"],
                result["store_id"],
                result["trans_date"],
            )
        ]

        result = result[PROCESSED_COLUMNS].copy()
        return result.reset_index(drop=True)
