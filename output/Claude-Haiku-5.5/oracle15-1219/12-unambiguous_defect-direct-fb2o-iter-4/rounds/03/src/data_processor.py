"""Data integration, cleansing, feature engineering and RFM segmentation.

Notes on the implementation:
    * The STL-style decomposition is implemented with pandas/numpy only
      (classic seasonal-trend decomposition with a centered moving-average
      trend, iterated seasonal smoothing and residual computation).
    * RFM scores use configurable industry-style thresholds
      (see DEFAULT_RFM_THRESHOLDS). A dimension counts as "high" only when
      its score is 3.
"""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_LABEL = "High Value"
# The PRD does not enumerate the relevant private domain types, so by default
# every non-empty private_domain_type is considered relevant. A custom list can
# be supplied to DataProcessor(relevant_private_domain_types=[...]).
DEFAULT_BRAND_NAME = "Unknown Brand"
DEFAULT_GIT_REPO = "UNKNOWN"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
# Repository-style detail URI referring to the warehouse (git_repo), the store
# (store_key and store_id) and the transaction date (YYYY-MM-DD).
DETAIL_LINK_TEMPLATE = "git://{repo}/stores/{store_key}/{store_id}/transactions/{date}"

DEFAULT_RFM_THRESHOLDS = {
    # recency in days: <= high -> 3, <= mid -> 2, otherwise 1
    "recency": {"high": 30, "mid": 90},
    # frequency in average monthly transactions: >= high -> 3, >= mid -> 2, otherwise 1
    "frequency": {"high": 0.8, "mid": 0.4},
    # monetary in average monthly amount: >= high -> 3, >= mid -> 2, otherwise 1
    "monetary": {"high": 800.0, "mid": 400.0},
}

SEGMENT_MAP = {
    # (R high, F high, M high) -> segment
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}
SEGMENT_ORDER = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_STAT_COLUMNS = [
    "segment", "store_count", "store_ratio", "amount_total", "amount_ratio",
]


def _normalize_text(value):
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ""
    return " ".join(str(value).split()).casefold()


def _join_key(series):
    """Normalized string key used only for joining tables."""
    return series.map(lambda v: "" if pd.isna(v) else str(v).strip())


class DataProcessor:
    """Runs the full cleansing / analysis pipeline on loaded tables."""

    def __init__(self, rfm_thresholds=None, decomposition_period=12,
                 relevant_private_domain_types=None):
        self.rfm_thresholds = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            for dim, values in rfm_thresholds.items():
                self.rfm_thresholds.setdefault(dim, {}).update(values)
        self.period = max(2, int(decomposition_period))
        self.relevant_domain_types = None
        if relevant_private_domain_types is not None:
            self.relevant_domain_types = {
                _normalize_text(v) for v in relevant_private_domain_types
            }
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

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    @staticmethod
    def _fill_brand(value):
        if value is None or pd.isna(value) or str(value).strip() == "":
            return DEFAULT_BRAND_NAME
        return value

    def _is_relevant_domain(self, value):
        norm = _normalize_text(value)
        if norm == "":
            return False
        if self.relevant_domain_types is None:
            return True
        return norm in self.relevant_domain_types

    def data_integration(self):
        """Clean, join and filter the loaded tables.

        Returns the joined rows of high-value stores (with all columns),
        after missing-value handling, outlier filtering and deduplication.
        """
        self._check_loaded()

        # Store dimension: fill brand names, parse opening date, filter stores.
        stores = self.store_df.copy()
        stores["brand_name"] = stores["brand_name"].apply(self._fill_brand)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        store_mask = (
            (stores["a_value_type"].apply(_normalize_text) == _normalize_text(HIGH_VALUE_LABEL))
            & (stores["private_domain_type"].apply(self._is_relevant_domain))
        )
        stores = stores[store_mask].copy()
        stores["_join_store_key"] = _join_key(stores["store_key"])

        # Sales detail: parse types, drop NULL amounts and invalid dates.
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["trans_date", "amount"]).copy()
        sales["_join_store_key"] = _join_key(sales["store_key"])
        sales["_join_biz_id"] = _join_key(sales["biz_id"])

        # Link sales with stores via store_key.
        merged = sales.merge(
            stores.drop(columns=["store_key"]), on="_join_store_key", how="inner"
        )
        merged["store_key"] = merged.pop("store_key") if "store_key" in merged else merged.get("store_key")

        # Outlier filtering: non-positive amounts or transactions before opening.
        merged = merged[
            (merged["amount"] > 0) & (merged["trans_date"] >= merged["opening_date"])
        ]

        # Deduplication on (biz_id, trans_date, store_id), keeping the latest.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=DEDUP_KEYS, keep="first")

        # Link with warehouse information via biz_id.
        warehouse = self.warehouse_df.copy()
        warehouse["_join_biz_id"] = _join_key(warehouse["biz_id"])
        warehouse = warehouse.drop_duplicates(subset=["_join_biz_id"])
        warehouse = warehouse.drop(columns=["biz_id"])
        merged = merged.merge(warehouse, on="_join_biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(DEFAULT_GIT_REPO)
        merged["brand_name"] = merged["brand_name"].apply(self._fill_brand)

        merged = merged.drop(columns=["_join_store_key", "_join_biz_id"], errors="ignore")
        result = merged.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return result

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Per store: recency (days since last transaction, up to now),
        frequency (transactions per month) and monetary (amount per month)."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = data.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (agg["last_date"] - agg["first_date"]).dt.days.to_numpy()
        months = np.maximum(span_days / 30.0, 1.0)

        recency = (now - agg["last_date"]).dt.days.to_numpy()
        frequency = agg["tx_count"].to_numpy(dtype=float) / months
        monetary = agg["total_amount"].to_numpy(dtype=float) / months

        return pd.DataFrame({
            "store_id": agg["store_id"].to_numpy(),
            "recency": recency,
            "frequency": frequency,
            "monetary": monetary,
        })[RFM_COLUMNS]

    # ------------------------------------------------------------------
    # Time-series decomposition (STL-style, pandas/numpy only)
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount into trend,
        seasonal and residual components. Returns the latest component
        values per store."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
            )
            values = monthly.to_numpy(dtype=float)
            if values.size == 0:
                continue
            comp = self._stl_like(values)
            rows.append({
                "store_id": store_id,
                "trend": float(comp["trend"][-1]),
                "seasonal": float(comp["seasonal"][-1]),
                "residual": float(comp["residual"][-1]),
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def _stl_like(self, y, n_iter=2):
        """Simplified STL: centered moving-average trend, seasonal cycle
        averaging over the period, iterated for refinement."""
        n = len(y)
        period = self.period
        series = pd.Series(y, dtype=float)

        window = max(1, min(period, n))
        if window > 1 and window % 2 == 0:
            window -= 1

        trend = series.rolling(window, center=True, min_periods=1).mean().to_numpy()
        seasonal = np.zeros(n)

        if n >= 2 * period:
            positions = np.arange(n) % period
            for _ in range(n_iter):
                detrended = pd.Series(y - trend)
                pos_mean = detrended.groupby(positions).mean()
                pos_mean = pos_mean - pos_mean.mean()
                seasonal = pos_mean.reindex(positions).to_numpy()
                deseason = pd.Series(y - seasonal)
                trend = deseason.rolling(window, center=True, min_periods=1).mean().to_numpy()

        residual = y - trend - seasonal
        return {"trend": trend, "seasonal": seasonal, "residual": residual}

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    @staticmethod
    def _score(values, cfg, lower_is_better=False):
        vals = np.asarray(values, dtype=float)
        if lower_is_better:
            score = np.where(vals <= cfg["high"], 3, np.where(vals <= cfg["mid"], 2, 1))
        else:
            score = np.where(vals >= cfg["high"], 3, np.where(vals >= cfg["mid"], 2, 1))
        return score.astype(int)

    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        t = self.rfm_thresholds
        out["R_score"] = self._score(out["recency"], t["recency"], lower_is_better=True)
        out["F_score"] = self._score(out["frequency"], t["frequency"])
        out["M_score"] = self._score(out["monetary"], t["monetary"])

        keys = zip(
            out["R_score"].to_numpy() == 3,
            out["F_score"].to_numpy() == 3,
            out["M_score"].to_numpy() == 3,
        )
        out["segment"] = [SEGMENT_MAP[k] for k in keys]
        return out

    def segment_statistics(self, processed_df):
        """Store-count and amount-contribution proportions per segment."""
        if processed_df is None or len(processed_df) == 0:
            return pd.DataFrame(columns=SEGMENT_STAT_COLUMNS)

        total_stores = processed_df["store_id"].nunique()
        total_amount = float(processed_df["amount"].sum())
        rows = []
        for seg in SEGMENT_ORDER:
            sub = processed_df[processed_df["segment"] == seg]
            store_count = int(sub["store_id"].nunique())
            amount_total = float(sub["amount"].sum())
            rows.append({
                "segment": seg,
                "store_count": store_count,
                "store_ratio": round(store_count / total_stores, 4) if total_stores else 0.0,
                "amount_total": round(amount_total, 2),
                "amount_ratio": round(amount_total / total_amount, 4) if total_amount else 0.0,
            })
        return pd.DataFrame(rows, columns=SEGMENT_STAT_COLUMNS)

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM metrics and STL trend into value_tag per store."""
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=TAG_COLUMNS)

        merged = rfm_df[["store_id", "monetary", "recency"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        trend = np.where(np.isnan(trend), monetary, trend)

        base = np.where(monetary > 0, monetary, np.nan)
        ratio = trend / base
        ratio = np.where(np.isfinite(ratio), ratio, 1.0)

        recency_mid = self.rfm_thresholds["recency"]["mid"]
        growth = ratio >= 1.05
        stable = (ratio >= 0.95) & (merged["recency"].to_numpy(dtype=float) <= recency_mid)
        tags = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        result_columns = list(integrated.columns) + [
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
        ]
        if integrated.empty:
            return pd.DataFrame(columns=result_columns)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = integrated.merge(rfm, on="store_id", how="left")
        result = result.merge(seg[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        result["detail_link"] = [
            DETAIL_LINK_TEMPLATE.format(
                repo=repo, store_key=sk, store_id=sid, date=f"{d:%Y-%m-%d}"
            )
            for repo, sk, sid, d in zip(
                result["git_repo"], result["store_key"], result["store_id"], result["trans_date"]
            )
        ]
        return result.reset_index(drop=True)
