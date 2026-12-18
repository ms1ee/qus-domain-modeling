"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""
from __future__ import annotations

from datetime import datetime
from typing import Optional, Tuple

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
# Relevant private domain types. None means every private domain type is relevant;
# only the high-value condition then restricts the stores that are kept.
RELEVANT_PRIVATE_DOMAIN_TYPES: Optional[Tuple[str, ...]] = None
DEFAULT_BRAND_NAME = "Unknown Brand"
DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

# Simplified STL configuration (seasonal period in months).
STL_PERIOD = 12
# Relative band around the average monthly amount used for value tags.
TREND_GROWTH_BAND = 0.05

# Configurable tier cut points on the percentile scale (lower/upper).
# Scores: pct > upper -> 3 (high), pct > lower -> 2 (medium), otherwise 1 (low).
RFM_QUANTILE_CUTS = (1.0 / 3.0, 2.0 / 3.0)

VALUE_GROWTH = "Growth High Value"
VALUE_STABLE = "Stable High Value"
VALUE_POTENTIAL = "Potential High Value"

# Key: (R is high, F is high, M is high); a dimension is high only at score 3.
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

JOINED_COLUMNS = [
    "store_key", "trans_date", "amount", "biz_id", "store_id", "brand_name",
    "org_path", "private_domain_type", "a_value_type", "opening_date", "git_repo",
]
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SEGMENT_COLUMNS = ["R_score", "F_score", "M_score", "segment"]
OUTPUT_COLUMNS = JOINED_COLUMNS + [
    "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
]


def _stl_like_components(y: np.ndarray, months: np.ndarray,
                         period: int = STL_PERIOD) -> Tuple[float, float, float]:
    """Simplified STL-style decomposition returning the latest trend, seasonal and residual.

    Trend: centered moving average. Seasonal: mean detrended value per calendar month
    (only when at least two full periods exist). Residual: y - trend - seasonal.
    """
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0
    y = np.asarray(y, dtype=float)
    if n < 4:
        trend = y.copy()
        seasonal = np.zeros(n)
    else:
        if n >= 2 * period:
            window = period + 1  # odd window for a symmetric centered average
        else:
            window = max(3, (n // 2) | 1)
        trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()
        if n >= 2 * period:
            detrended = pd.Series(y - trend)
            pattern = detrended.groupby(months).mean()
            pattern = pattern - pattern.mean()
            seasonal = pd.Series(months).map(pattern).to_numpy(dtype=float)
            seasonal = np.nan_to_num(seasonal, nan=0.0)
        else:
            seasonal = np.zeros(n)
    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Loads simulated tables and runs the analytics pipeline."""

    def __init__(self) -> None:
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df: pd.DataFrame, sales_df: pd.DataFrame, warehouse_df: pd.DataFrame) -> None:
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _require_loaded(self) -> None:
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------ integration
    def data_integration(self) -> pd.DataFrame:
        """Join store, sales and warehouse tables and keep high-value stores.

        Store dimension attributes take precedence over same-named sales columns, and
        warehouse attributes take precedence over same-named columns from the prior join,
        so no *_x / *_y suffixed columns are produced.
        """
        self._require_loaded()

        # Store dimension: one row per store_key.
        stores = self.store_df.drop_duplicates(subset=["store_key"], keep="first")
        store_extra = [c for c in stores.columns if c != "store_key"]

        # Sales detail: drop columns that the store dimension supplies.
        sales = self.sales_df.drop(
            columns=[c for c in store_extra if c in self.sales_df.columns], errors="ignore"
        )
        joined = sales.merge(stores, on="store_key", how="inner")

        # Warehouse information: one row per biz_id; it supplies its own columns.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")
        wh_extra = [c for c in warehouse.columns if c != "biz_id"]
        joined = joined.drop(columns=[c for c in wh_extra if c in joined.columns], errors="ignore")
        joined = joined.merge(warehouse, on="biz_id", how="left")

        a_type = joined["a_value_type"].astype(str).str.strip()
        mask = a_type == HIGH_VALUE_TYPE
        if RELEVANT_PRIVATE_DOMAIN_TYPES is not None:
            mask = mask & joined["private_domain_type"].isin(RELEVANT_PRIVATE_DOMAIN_TYPES)
        return joined[mask].reset_index(drop=True)

    # -------------------------------------------------------------- cleansing
    def _cleanse(self, df: pd.DataFrame) -> pd.DataFrame:
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        brand = data["brand_name"]
        empty = brand.isna() | brand.astype(str).str.strip().eq("")
        data["brand_name"] = brand.where(~empty, DEFAULT_BRAND_NAME)

        data = data[data["amount"].notna()]
        data = data[data["amount"] > 0]
        data = data[data["trans_date"].notna()]
        data = data[data["opening_date"].isna() | (data["trans_date"] >= data["opening_date"])]

        # Deduplicate on composite key, keeping the latest record (trans_date descending).
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=DEDUP_KEYS, keep="first")
        return data.reset_index(drop=True)

    @staticmethod
    def _prepare_sales(df: pd.DataFrame) -> pd.DataFrame:
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """One row per store: store_id, recency (days), frequency (per month), monetary (per month)."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=RFM_COLUMNS)
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        span_days = (agg["last_date"] - agg["first_date"]).dt.days.to_numpy(dtype=float)
        months = np.maximum(span_days / 30.0, 1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0).to_numpy(dtype=int)

        return pd.DataFrame({
            "store_id": agg["store_id"].to_numpy(),
            "recency": recency,
            "frequency": agg["tx_count"].to_numpy(dtype=float) / months,
            "monetary": agg["total_amount"].to_numpy(dtype=float) / months,
        })

    # ----------------------------------------------------- time-series decomp
    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """STL-style decomposition of each store's monthly transaction amount."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.set_index("trans_date")["amount"].resample("MS").sum()
            y = monthly.to_numpy(dtype=float)
            months = monthly.index.month.to_numpy()
            trend, seasonal, residual = _stl_like_components(y, months)
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        if not rows:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """Label each store with value_tag from RFM monetary level and STL trend."""
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=TAG_COLUMNS)

        store_ids = rfm_df["store_id"].to_numpy()
        base = pd.to_numeric(rfm_df["monetary"], errors="coerce").to_numpy(dtype=float)

        if decomp_df is not None and len(decomp_df) > 0:
            trend_series = pd.Series(
                decomp_df["trend"].to_numpy(dtype=float),
                index=decomp_df["store_id"].to_numpy(),
            )
            trend = trend_series.reindex(store_ids).to_numpy(dtype=float)
        else:
            trend = np.full(len(store_ids), np.nan)
        trend = np.where(np.isnan(trend), base, trend)

        band = TREND_GROWTH_BAND
        tags = np.where(
            base <= 0,
            VALUE_STABLE,
            np.where(
                trend > base * (1 + band),
                VALUE_GROWTH,
                np.where(trend >= base * (1 - band), VALUE_STABLE, VALUE_POTENTIAL),
            ),
        )
        return pd.DataFrame({"store_id": store_ids, "value_tag": tags})

    # ------------------------------------------------------- RFM segmentation
    @staticmethod
    def _tier_score(values, higher_is_better: bool) -> np.ndarray:
        """Score 1 (low) to 3 (high) using configurable percentile cut points."""
        s = pd.to_numeric(pd.Series(values), errors="coerce").astype(float)
        if s.empty:
            return np.array([], dtype=int)
        if not higher_is_better:
            s = -s
        pct = s.rank(method="average", pct=True).to_numpy(dtype=float)
        low_cut, high_cut = RFM_QUANTILE_CUTS
        score = np.where(pct > high_cut, 3, np.where(pct > low_cut, 2, 1))
        return score.astype(int)

    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Add R_score, F_score, M_score (1-3) and the 8-way segment label."""
        df = rfm_df.copy()
        if df.empty:
            for col in SEGMENT_COLUMNS:
                df[col] = pd.Series(dtype=object)
            return df

        df["R_score"] = self._tier_score(df["recency"], higher_is_better=False)
        df["F_score"] = self._tier_score(df["frequency"], higher_is_better=True)
        df["M_score"] = self._tier_score(df["monetary"], higher_is_better=True)

        r_high = df["R_score"].to_numpy() == 3
        f_high = df["F_score"].to_numpy() == 3
        m_high = df["M_score"].to_numpy() == 3
        df["segment"] = [
            SEGMENT_NAMES[(bool(r), bool(f), bool(m))]
            for r, f, m in zip(r_high, f_high, m_high)
        ]
        return df

    # ---------------------------------------------------------- full pipeline
    @staticmethod
    def _build_detail_link(git_repo, store_id, trans_date) -> str:
        """Repository URI referring to the warehouse, the store and the transaction date."""
        repo = "unknown" if pd.isna(git_repo) else str(git_repo).strip()
        date_str = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
        return f"repo://{repo}/stores/{store_id}/transactions/{date_str}"

    def process_all(self) -> pd.DataFrame:
        """Run the full pipeline; returns one row per (deduplicated) transaction."""
        self._require_loaded()
        joined = self.data_integration()
        if joined.empty:
            return pd.DataFrame(columns=OUTPUT_COLUMNS)

        clean = self._cleanse(joined)
        if clean.empty:
            return pd.DataFrame(columns=OUTPUT_COLUMNS)

        sales_input = clean[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(sales_input)
        decomp = self.time_series_decomposition(sales_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = clean.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self._build_detail_link(repo, sid, dt)
            for repo, sid, dt in zip(result["git_repo"], result["store_id"], result["trans_date"])
        ]
        result = result.sort_values(["biz_id", "trans_date", "store_id"], na_position="last")
        return result[OUTPUT_COLUMNS].reset_index(drop=True)
