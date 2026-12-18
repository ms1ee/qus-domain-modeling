"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
DETAIL_LINK_BASE = "https://simulated-detail.local/high-value-stores/detail"
STL_PERIOD = 12
_JOIN_KEY = "_join_key"

VALUE_TAG_GROWTH = "Growth High Value"
VALUE_TAG_STABLE = "Stable High Value"
VALUE_TAG_POTENTIAL = "Potential High Value"

SEGMENT_MAP = {
    # (R is high, F is high, M is high)
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}

# Threshold configuration per dimension: (tier2_threshold, tier3_threshold), expressed in
# the "good" direction. For recency, tier 3 when recency <= tier3_threshold and
# tier 2 when recency <= tier2_threshold. For frequency and monetary, tier 3 when
# value >= tier3_threshold and tier 2 when value >= tier2_threshold.
# None means data-driven thresholds (1/3 and 2/3 quantiles).
DEFAULT_THRESHOLDS: Dict[str, Optional[Tuple[float, float]]] = {
    "recency": None,
    "frequency": None,
    "monetary": None,
}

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


def _moving_average(values: np.ndarray, window: int) -> np.ndarray:
    """Centered moving average with partial windows at the edges."""
    values = np.asarray(values, dtype=float)
    if window <= 1:
        return values.copy()
    return (
        pd.Series(values, dtype=float)
        .rolling(window=window, center=True, min_periods=1)
        .mean()
        .to_numpy()
    )


def _stl_decompose(y: np.ndarray, period: int = STL_PERIOD, iterations: int = 2):
    """
    Simplified STL decomposition (Seasonal-Trend decomposition).

    Trend is extracted with an iterated centered smoother; seasonal is the
    centered mean of detrended values per position in the cycle; residual is the remainder.
    Seasonality is only estimated when at least two full periods are available.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        empty = np.zeros(0)
        return empty, empty, empty

    use_seasonal = n >= 2 * period
    if use_seasonal:
        window = 13
    else:
        window = max(1, n // 3)
        if window % 2 == 0:
            window += 1
        window = min(window, n)

    seasonal = np.zeros(n)
    trend = y.copy()
    positions = np.arange(n) % period
    for _ in range(iterations):
        deseasonalized = y - seasonal
        trend = _moving_average(deseasonalized, window)
        detrended = y - trend
        if use_seasonal:
            cycle = np.array(
                [detrended[positions == p].mean() for p in range(period)], dtype=float
            )
            cycle = cycle - cycle.mean()
            seasonal = cycle[positions]

    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """Runs the full cleansing, feature engineering and segmentation pipeline."""

    def __init__(self, thresholds: Optional[Dict[str, Optional[Tuple[float, float]]]] = None) -> None:
        self.thresholds = dict(DEFAULT_THRESHOLDS)
        if thresholds:
            self.thresholds.update(thresholds)
        self.store_df: Optional[pd.DataFrame] = None
        self.sales_df: Optional[pd.DataFrame] = None
        self.warehouse_df: Optional[pd.DataFrame] = None
        self.integrated_df: Optional[pd.DataFrame] = None
        self.cleaned_df: Optional[pd.DataFrame] = None
        self.rfm_df: Optional[pd.DataFrame] = None
        self.decomp_df: Optional[pd.DataFrame] = None
        self.tags_df: Optional[pd.DataFrame] = None
        self.processed_df: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df: pd.DataFrame, sales_df: pd.DataFrame, warehouse_df: pd.DataFrame) -> None:
        if store_df is None or sales_df is None or warehouse_df is None:
            raise ValueError("store_df, sales_df and warehouse_df must all be provided")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    @staticmethod
    def _join_key(series: pd.Series) -> pd.Series:
        """String join key that tolerates type and whitespace differences."""
        text = series.astype(str).str.strip()
        numeric = pd.to_numeric(text, errors="coerce")
        is_num = numeric.notna()
        text = text.where(~is_num, numeric.map(lambda v: str(int(v)) if float(v).is_integer() else str(v)))
        return text

    def data_integration(self) -> pd.DataFrame:
        """Join store, sales and warehouse tables and keep only High Value stores."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data must be loaded with load_data() before integration")

        store = self.store_df.copy()
        store["brand_name"] = store["brand_name"].fillna(DEFAULT_BRAND_NAME)
        store["brand_name"] = store["brand_name"].replace("", DEFAULT_BRAND_NAME)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        value_type = store["a_value_type"].astype(str).str.strip().str.lower()
        store = store[value_type == HIGH_VALUE_TYPE.lower()].copy()
        store[_JOIN_KEY] = self._join_key(store["store_key"])
        store = store.drop(columns=["store_key"])
        store = store.drop_duplicates(subset=[_JOIN_KEY], keep="first")

        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales[_JOIN_KEY] = self._join_key(sales["store_key"])

        # Link store dimension and sales detail via store_key; sales rows whose store
        # is not High Value have no match and are dropped by the inner join.
        joined = sales.merge(store, on=_JOIN_KEY, how="inner")
        joined = joined.drop(columns=[_JOIN_KEY])

        # Link sales detail with warehouse information via biz_id.
        warehouse = self.warehouse_df.copy()
        warehouse["_biz_key"] = self._join_key(warehouse["biz_id"])
        warehouse = warehouse.drop(columns=["biz_id"]).drop_duplicates(subset=["_biz_key"])
        joined["_biz_key"] = self._join_key(joined["biz_id"])
        joined = joined.merge(warehouse, on="_biz_key", how="left")
        joined = joined.drop(columns=["_biz_key"]).reset_index(drop=True)
        self.integrated_df = joined
        return joined.copy()

    def _clean(self, df: pd.DataFrame) -> pd.DataFrame:
        """Missing-value removal, outlier filtering and composite-key deduplication."""
        d = df.copy()
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["opening_date"] = pd.to_datetime(d["opening_date"], errors="coerce")

        # Missing values: NULL amount / date records are removed.
        d = d[d["amount"].notna() & d["trans_date"].notna()]
        # Outliers: non-positive amounts and transactions before store opening.
        d = d[d["amount"] > 0]
        before_opening = d["opening_date"].notna() & (d["trans_date"] < d["opening_date"])
        d = d[~before_opening]

        # Deduplication on biz_id + trans_date + store_id, keeping the first row
        # after sorting by trans_date in descending order.
        d = d.sort_values("trans_date", ascending=False, kind="mergesort")
        d = d.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        d = d.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return d.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        One row per store with:
          recency   - days from the store's last transaction to now
          frequency - average monthly transaction count
          monetary  - average monthly transaction amount
        """
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now())
        grp = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                frequency=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        span_days = (grp["last_date"] - grp["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0)
        recency = (now - grp["last_date"]).dt.days

        result = pd.DataFrame(
            {
                "store_id": grp["store_id"].values,
                "recency": recency.astype(int).values,
                "frequency": (grp["frequency"] / months).values,
                "monetary": (grp["total_amount"] / months).values,
            },
            columns=columns,
        )
        return result

    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Apply STL-style decomposition to each store's monthly transaction amount.
        One row per store with:
          trend    - slope of the trend component (amount change per month)
          seasonal - amplitude of the seasonal component (max - min)
          residual - standard deviation of the residual component
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=columns)
        d["month"] = d["trans_date"].dt.to_period("M").dt.to_timestamp()

        records = []
        for store_id, group in d.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum().sort_index()
            full_index = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            series = monthly.reindex(full_index, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(series)
            n = len(trend)
            slope = float(np.polyfit(np.arange(n), trend, 1)[0]) if n >= 2 else 0.0
            records.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": float(seasonal.max() - seasonal.min()) if n else 0.0,
                    "residual": float(np.std(residual)) if n else 0.0,
                }
            )
        return pd.DataFrame(records, columns=columns)

    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """One row per store with value_tag derived from the STL trend and monetary value."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        if decomp_df is not None and not decomp_df.empty:
            trend_map = decomp_df.set_index("store_id")["trend"]
        else:
            trend_map = pd.Series(dtype=float)

        store_ids = rfm_df["store_id"].values
        trend = pd.Series(store_ids).map(trend_map).astype(float).fillna(0.0).to_numpy()
        monetary = rfm_df["monetary"].astype(float).to_numpy()
        median_monetary = float(np.median(monetary))

        tags = np.select(
            [trend > 0, monetary >= median_monetary],
            [VALUE_TAG_GROWTH, VALUE_TAG_STABLE],
            default=VALUE_TAG_POTENTIAL,
        )
        return pd.DataFrame({"store_id": store_ids, "value_tag": tags}, columns=columns)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def _cutoffs(self, name: str, series: pd.Series) -> Tuple[float, float]:
        """Return (tier2_threshold, tier3_threshold) in the 'good' direction."""
        configured = self.thresholds.get(name)
        if configured is not None:
            return float(configured[0]), float(configured[1])
        if name == "recency":
            # Lower recency is better: tier 3 is the best third.
            return float(series.quantile(2 / 3)), float(series.quantile(1 / 3))
        return float(series.quantile(1 / 3)), float(series.quantile(2 / 3))

    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Add R_score, F_score, M_score (1-3, 3 = best) and segment columns."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        recency = out["recency"].astype(float)
        frequency = out["frequency"].astype(float)
        monetary = out["monetary"].astype(float)

        r2, r3 = self._cutoffs("recency", recency)
        f2, f3 = self._cutoffs("frequency", frequency)
        m2, m3 = self._cutoffs("monetary", monetary)

        out["R_score"] = np.select([recency <= r3, recency <= r2], [3, 2], default=1).astype(int)
        out["F_score"] = np.select([frequency >= f3, frequency >= f2], [3, 2], default=1).astype(int)
        out["M_score"] = np.select([monetary >= m3, monetary >= m2], [3, 2], default=1).astype(int)

        segments = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = segments
        return out

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self) -> pd.DataFrame:
        """Run integration, cleansing, feature engineering and segmentation; one row per transaction."""
        integrated = self.data_integration()
        cleaned = self._clean(integrated)
        self.cleaned_df = cleaned

        if cleaned.empty:
            self.processed_df = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self.processed_df.copy()

        base = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        self.rfm_df = rfm
        self.decomp_df = decomp
        self.tags_df = tags

        result = cleaned.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        # Detail link: parameters filled from the row, trans_date formatted as YYYY-MM-DD.
        date_text = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            DETAIL_LINK_BASE
            + "?store_key=" + result["store_key"].astype(str)
            + "&store_id=" + result["store_id"].astype(str)
            + "&biz_id=" + result["biz_id"].astype(str)
            + "&trans_date=" + date_text
        )
        result = result.reset_index(drop=True)
        self.processed_df = result
        return result.copy()
