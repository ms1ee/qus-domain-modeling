"""Data cleansing, feature engineering, RFM segmentation and STL-style decomposition.

The module works purely with pandas and numpy. The STL (Seasonal and Trend
decomposition using Loess) decomposition is implemented here with a compact
LOESS smoother so that no statsmodels dependency is required.
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, Optional, Tuple
from urllib.parse import urlencode

import numpy as np
import pandas as pd

DEFAULT_BRAND = "Unknown Brand"
DEFAULT_WAREHOUSE = "Unknown Warehouse"
HIGH_VALUE_TYPE = "High Value"
STL_PERIOD = 12
TREND_TAG_BAND = 0.05
DETAIL_LINK_BASE = "https://retail-analytics.example.com/data-detail"

# Configurable industry thresholds.
#   recency_days: (score-3 upper bound, score-2 upper bound); smaller recency is better.
#   frequency_per_month: (score-3 lower bound, score-2 lower bound); bigger is better.
#   monetary: (score-2 lower bound, score-3 lower bound) in monthly amount, or None
#             to derive tercile cut points from the data.
RFM_THRESHOLDS: Dict[str, Optional[Tuple[float, float]]] = {
    "recency_days": (30.0, 90.0),
    "frequency_per_month": (4.0, 2.0),
    "monetary": None,
}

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

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]

STORE_REQUIRED = ["store_key", "a_value_type"]
SALES_REQUIRED = ["trans_date", "store_key", "amount", "biz_id"]
WAREHOUSE_REQUIRED = ["biz_id"]


def _to_float(value) -> float:
    if value is None:
        return np.nan
    try:
        return float(value)
    except (TypeError, ValueError):
        return np.nan


def _coerce_amount(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.map(_to_float), errors="coerce").astype(float)


def _normalize_key(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip()


def _odd_at_least(value: int, minimum: int) -> int:
    value = max(int(value), minimum)
    return value if value % 2 == 1 else value + 1


def _loess_1d(y: np.ndarray, window: int) -> np.ndarray:
    """Local linear LOESS smoother with tricube weights over the index axis."""
    n = len(y)
    if n == 0:
        return np.zeros(0)
    if n < 3:
        return np.full(n, float(np.mean(y)))
    upper = n if n % 2 == 1 else n - 1
    window = min(_odd_at_least(window, 3), upper)
    x = np.arange(n, dtype=float)
    fitted = np.empty(n, dtype=float)
    for i in range(n):
        dist = np.abs(x - i)
        idx = np.argsort(dist, kind="stable")[:window]
        d = dist[idx]
        h = d.max()
        if h <= 0:
            h = 1.0
        w = np.clip(1.0 - (d / h) ** 3, 0.0, None) ** 3
        if w.sum() <= 0:
            fitted[i] = float(np.mean(y[idx]))
            continue
        sw = np.sqrt(w)
        design = np.column_stack([np.ones(window), x[idx] - i]) * sw[:, None]
        target = y[idx] * sw
        beta = np.linalg.lstsq(design, target, rcond=None)[0]
        fitted[i] = float(beta[0])
    return fitted


def _moving_average(x: np.ndarray, k: int) -> np.ndarray:
    k = max(1, int(k))
    left = k // 2
    right = k - 1 - left
    padded = np.pad(x, (left, right), mode="edge")
    return np.convolve(padded, np.ones(k) / k, mode="valid")


def _stl_decompose(y: np.ndarray, period: int, inner_iterations: int = 2):
    """Simplified STL decomposition returning (trend, seasonal, residual) arrays."""
    n = len(y)
    trend_window = _odd_at_least(period + 1, 3)
    seasonal = np.zeros(n, dtype=float)
    if n < 3:
        trend = y.astype(float).copy()
    elif n < 2 * period:
        trend = _loess_1d(y.astype(float), trend_window)
    else:
        trend = np.zeros(n, dtype=float)
        for _ in range(inner_iterations):
            detrended = y - trend
            cycle = np.zeros(n, dtype=float)
            for k in range(period):
                idx = np.arange(k, n, period)
                cycle[idx] = _loess_1d(detrended[idx], 7)
            low = _moving_average(cycle, period)
            seasonal = cycle - low
            deseasonalized = y - seasonal
            trend = _loess_1d(deseasonalized, trend_window)
    residual = y - trend - seasonal
    return trend, seasonal, residual


def _check_columns(df: pd.DataFrame, required, name: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{name} table is missing required column(s): {', '.join(missing)}")


class DataProcessor:
    """Runs cleansing, RFM metrics, STL decomposition, segmentation and tagging."""

    def __init__(self) -> None:
        self._store_df: Optional[pd.DataFrame] = None
        self._sales_df: Optional[pd.DataFrame] = None
        self._warehouse_df: Optional[pd.DataFrame] = None
        self.processed_df: Optional[pd.DataFrame] = None

    # ----------------------------------------------------------- loading
    def load_data(
        self,
        store_df: pd.DataFrame,
        sales_df: pd.DataFrame,
        warehouse_df: pd.DataFrame,
    ) -> None:
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()
        self.processed_df = None

    def _require_loaded(self) -> None:
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded; call load_data() first.")

    # ------------------------------------------------------- integration
    def _clean_store_table(self, store_df: pd.DataFrame) -> pd.DataFrame:
        _check_columns(store_df, STORE_REQUIRED, "store")
        df = store_df.copy()
        df["store_key"] = _normalize_key(df["store_key"])
        if "store_id" not in df.columns:
            df["store_id"] = df["store_key"]
        if "brand_name" not in df.columns:
            df["brand_name"] = None
        if "org_path" not in df.columns:
            df["org_path"] = None
        if "private_domain_type" not in df.columns:
            df["private_domain_type"] = None
        if "opening_date" not in df.columns:
            df["opening_date"] = pd.NaT
        brand = df["brand_name"]
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        df["brand_name"] = brand.where(~blank, DEFAULT_BRAND)
        df["opening_date"] = pd.to_datetime(df["opening_date"], errors="coerce")
        df = df.drop_duplicates(subset=["store_key"], keep="first")
        keep = ["store_key", "store_id", "brand_name", "org_path",
                "private_domain_type", "a_value_type", "opening_date"]
        return df[keep].reset_index(drop=True)

    def _clean_sales_table(self, sales_df: pd.DataFrame) -> pd.DataFrame:
        _check_columns(sales_df, SALES_REQUIRED, "sales")
        df = sales_df.copy()
        df["store_key"] = _normalize_key(df["store_key"])
        df["biz_id"] = _normalize_key(df["biz_id"])
        df["trans_date"] = pd.to_datetime(df["trans_date"], errors="coerce")
        df["amount"] = _coerce_amount(df["amount"])
        df = df.dropna(subset=["amount", "trans_date"])  # remove NULL amounts
        return df[SALES_REQUIRED].reset_index(drop=True)

    def data_integration(self) -> pd.DataFrame:
        """Join store dimension, sales detail and warehouse tables on store_key and biz_id.

        Cleansing rules (non-positive amounts, transactions before opening date,
        composite-key deduplication) are applied. The High Value restriction
        (a_value_type == 'High Value') is applied as the conditional filter in
        process_all(), so this join keeps every store's sales rows.
        """
        self._require_loaded()
        stores = self._clean_store_table(self._store_df)
        sales = self._clean_sales_table(self._sales_df)

        _check_columns(self._warehouse_df, WAREHOUSE_REQUIRED, "warehouse")
        warehouses = self._warehouse_df.copy()
        warehouses["biz_id"] = _normalize_key(warehouses["biz_id"])
        if "git_repo" not in warehouses.columns:
            warehouses["git_repo"] = DEFAULT_WAREHOUSE
        warehouses = warehouses.drop_duplicates(subset=["biz_id"], keep="first")
        warehouses = warehouses[["biz_id", "git_repo"]]

        # Link sales detail to store dimension via store_key
        joined = sales.merge(stores, on="store_key", how="inner")
        joined = joined[joined["amount"] > 0]  # outlier: non-positive amounts
        has_opening = joined["opening_date"].notna()
        joined = joined[~has_opening | (joined["trans_date"] >= joined["opening_date"])]
        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        # Link sales with warehouse via biz_id
        joined = joined.merge(warehouses, on="biz_id", how="left")
        joined["git_repo"] = joined["git_repo"].fillna(DEFAULT_WAREHOUSE)
        joined = joined.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return joined

    @staticmethod
    def _retain_high_value(df: pd.DataFrame) -> pd.DataFrame:
        """Conditional filter: retain only stores with a_value_type='High Value'."""
        if df.empty or "a_value_type" not in df.columns:
            return df
        value_type = df["a_value_type"].astype(str).str.strip().str.lower()
        return df[value_type == HIGH_VALUE_TYPE.lower()].reset_index(drop=True)

    # --------------------------------------------------------- helpers
    @staticmethod
    def _prepare_transactions(df: pd.DataFrame) -> pd.DataFrame:
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = _coerce_amount(data["amount"])
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    # ------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """One row per store: store_id, recency, frequency, monetary."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        data = self._prepare_transactions(df)
        now = pd.Timestamp(datetime.now())
        records = []
        for store_id, grp in data.groupby("store_id", sort=True):
            first = grp["trans_date"].min()
            last = grp["trans_date"].max()
            recency = max(int((now - last).days), 0)
            months = max((last - first).days / 30.0, 1.0)
            frequency = len(grp) / months
            monetary = float(grp["amount"].sum()) / months
            records.append(
                {
                    "store_id": store_id,
                    "recency": int(recency),
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(records, columns=RFM_COLUMNS)

    # ------------------------------------------------------------- STL
    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """One row per store with trend, seasonal and residual (latest values)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = self._prepare_transactions(df)
        records = []
        for store_id, grp in data.groupby("store_id", sort=True):
            monthly = grp.set_index("trans_date")["amount"].resample("MS").mean()
            full_index = pd.date_range(monthly.index.min(), monthly.index.max(), freq="MS")
            monthly = monthly.reindex(full_index).interpolate(limit_direction="both")
            monthly = monthly.ffill().bfill()
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(y, STL_PERIOD)
            records.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(records, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """One row per store with value_tag derived from RFM monetary and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)
        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty and "trend" in decomp_df.columns:
            dec = decomp_df[["store_id", "trend"]]
        else:
            dec = pd.DataFrame({"store_id": [], "trend": []})
        merged = base.merge(dec, on="store_id", how="left")
        monetary = merged["monetary"].astype(float).to_numpy()
        trend = merged["trend"].fillna(0.0).astype(float).to_numpy()
        base_amount = np.where(np.abs(monetary) > 0, np.abs(monetary), 1.0)
        ratio = trend / base_amount
        tags = np.select(
            [ratio > TREND_TAG_BAND, ratio >= -TREND_TAG_BAND],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame(
            {"store_id": merged["store_id"].to_numpy(), "value_tag": tags},
            columns=TAG_COLUMNS,
        )

    # ------------------------------------------------------ segmentation
    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        rec_hi, rec_mid = RFM_THRESHOLDS["recency_days"]
        rec = out["recency"].astype(float)
        out["R_score"] = np.select([rec <= rec_hi, rec <= rec_mid], [3, 2], default=1).astype(int)

        fr_hi, fr_mid = RFM_THRESHOLDS["frequency_per_month"]
        freq = out["frequency"].astype(float)
        out["F_score"] = np.select([freq >= fr_hi, freq >= fr_mid], [3, 2], default=1).astype(int)

        mon = out["monetary"].astype(float)
        mon_cfg = RFM_THRESHOLDS["monetary"]
        if mon_cfg is None:
            low_cut = float(mon.quantile(1 / 3))
            high_cut = float(mon.quantile(2 / 3))
        else:
            low_cut, high_cut = mon_cfg
        out["M_score"] = np.select([mon >= high_cut, mon >= low_cut], [3, 2], default=1).astype(int)

        keys = [
            (bool(r == 3), bool(f == 3), bool(m == 3))
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = [SEGMENT_MAP[k] for k in keys]
        return out

    # ---------------------------------------------------------- pipeline
    @staticmethod
    def _build_detail_links(df: pd.DataFrame) -> pd.Series:
        date_str = pd.to_datetime(df["trans_date"]).dt.strftime("%Y-%m-%d")
        links = []
        for store_key, store_id, biz_id, day in zip(
            df["store_key"], df["store_id"], df["biz_id"], date_str
        ):
            query = urlencode(
                [
                    ("store_key", str(store_key)),
                    ("store_id", str(store_id)),
                    ("biz_id", str(biz_id)),
                    ("trans_date", str(day)),
                ]
            )
            links.append(f"{DETAIL_LINK_BASE}?{query}")
        return pd.Series(links, index=df.index, dtype=object)

    def process_all(self) -> pd.DataFrame:
        """Run the whole pipeline on High Value stores; one row per transaction."""
        integrated = self._retain_high_value(self.data_integration())
        if integrated.empty:
            result = integrated.copy()
            result["detail_link"] = pd.Series(dtype=object)
            for col in PROCESSED_EXTRA_COLUMNS:
                if col not in result.columns:
                    result[col] = pd.Series(dtype=object)
            self.processed_df = result
            return result

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        metrics = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = integrated.merge(metrics, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = self._build_detail_links(result)
        self.processed_df = result
        return result
