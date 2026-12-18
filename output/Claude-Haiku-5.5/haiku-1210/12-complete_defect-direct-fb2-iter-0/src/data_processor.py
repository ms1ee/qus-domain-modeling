"""Data cleansing, feature engineering, RFM segmentation and time-series decomposition."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd


RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
INTEGRATION_COLUMNS = [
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
PROCESSED_COLUMNS = INTEGRATION_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]

_STORE_KEY_NORM = "__store_key_norm"
_BIZ_KEY_NORM = "__biz_id_norm"


def normalize_key(value: Any) -> str:
    """Canonical string form of an identifier.

    Integral numbers (int, float 1.0, numpy types, numeric strings like "1.0")
    are rendered without decimals so that equal keys always compare equal.
    """
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, (bool, np.bool_)):
        return str(value)
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        if float(value).is_integer():
            return str(int(value))
        return str(float(value))
    text = str(value).strip()
    try:
        num = float(text)
        if num.is_integer():
            return str(int(num))
    except ValueError:
        pass
    return text


class DataProcessor:
    """Loads simulated tables, cleanses them, and derives RFM / STL / tag features."""

    DEFAULT_BRAND = "Unknown Brand"
    HIGH_VALUE_TYPE = "High Value"
    TREND_BAND = 0.05
    STL_PERIOD = 12
    DETAIL_BASE_URL = "https://ops.example.local/simulated/detail"

    # Configurable industry thresholds used for R/F/M scoring.
    # Recency is in days (smaller is better); frequency is transactions per month;
    # monetary is average monthly transaction amount.
    DEFAULT_THRESHOLDS: Dict[str, float] = {
        "recency_high_days": 30,
        "recency_mid_days": 90,
        "frequency_high": 2.0,
        "frequency_mid": 1.0,
        "monetary_high": 2000.0,
        "monetary_mid": 800.0,
    }

    # (R high, F high, M high) -> segment name
    SEGMENT_MAP: Dict[Tuple[bool, bool, bool], str] = {
        (True, True, True): "High-Value Customer",
        (False, True, True): "Important Retention Customer",
        (True, False, True): "Important Development Customer",
        (False, False, True): "Important Recovery Customer",
        (True, True, False): "General Value Customer",
        (False, True, False): "General Retained Customer",
        (True, False, False): "General Development Customer",
        (False, False, False): "General New Customer",
    }

    def __init__(self, thresholds: Optional[Dict[str, float]] = None) -> None:
        self.thresholds: Dict[str, float] = dict(self.DEFAULT_THRESHOLDS)
        if thresholds:
            self.thresholds.update(thresholds)
        self._store_df: Optional[pd.DataFrame] = None
        self._sales_df: Optional[pd.DataFrame] = None
        self._warehouse_df: Optional[pd.DataFrame] = None
        self._processed_df: Optional[pd.DataFrame] = None

    # ------------------------------------------------------------- loading
    def load_data(
        self,
        store_df: pd.DataFrame,
        sales_df: pd.DataFrame,
        warehouse_df: pd.DataFrame,
    ) -> None:
        """Store copies of the three source tables."""
        self._store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self._sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self._warehouse_df = warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()

    def _require_loaded(self) -> None:
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded; call load_data() first.")

    # --------------------------------------------------- integration / cleanse
    def data_integration(self) -> pd.DataFrame:
        """Cleanse, filter (High Value stores only), join and deduplicate the loaded tables.

        Returns the joined rows with all columns of the loaded tables.
        """
        self._require_loaded()
        store = self._store_df.copy()
        sales = self._sales_df.copy()
        wh = self._warehouse_df.copy()

        if store.empty or sales.empty or wh.empty:
            return pd.DataFrame(columns=INTEGRATION_COLUMNS)

        # Optional store columns: create them when absent so downstream steps work.
        if "brand_name" not in store.columns:
            store["brand_name"] = np.nan
        if "opening_date" not in store.columns:
            store["opening_date"] = pd.NaT

        # Missing value handling: store brand names.
        brand = store["brand_name"]
        blank = brand.isna() | brand.map(lambda v: str(v).strip() == "")
        store.loc[blank, "brand_name"] = self.DEFAULT_BRAND

        # Conditional filter: High Value stores only.
        store = store[store["a_value_type"].astype(str).str.strip() == self.HIGH_VALUE_TYPE].copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # Sales cleansing: NULL amounts, non-positive amounts and invalid dates.
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales[
            sales["amount"].notna()
            & sales["trans_date"].notna()
            & (sales["amount"] > 0)
        ].copy()
        # The store dimension table is the authority for store_id.
        sales = sales.drop(columns=["store_id"], errors="ignore")

        # Normalized join keys (robust to dtype differences such as int vs float vs str).
        store[_STORE_KEY_NORM] = store["store_key"].map(normalize_key)
        sales[_STORE_KEY_NORM] = sales["store_key"].map(normalize_key)
        sales[_BIZ_KEY_NORM] = sales["biz_id"].map(normalize_key)
        wh[_BIZ_KEY_NORM] = wh["biz_id"].map(normalize_key)

        # Join store dimension and sales detail via store_key.
        merged = sales.merge(
            store.drop(columns=["store_key"]),
            on=_STORE_KEY_NORM,
            how="inner",
            suffixes=("", "_store"),
        )

        # Outlier filtering: transactions earlier than store opening date
        # (only applied where an opening date is known).
        known_open = merged["opening_date"].notna()
        merged = merged[~known_open | (merged["trans_date"] >= merged["opening_date"])]

        # Join sales detail with warehouse information via biz_id.
        merged = merged.merge(
            wh.drop(columns=["biz_id"]),
            on=_BIZ_KEY_NORM,
            how="inner",
            suffixes=("", "_wh"),
        )

        # Deduplication on biz_id + trans_date + store_id, keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)

        # Drop only the helper join keys; keep all other columns.
        merged = merged.drop(columns=[_STORE_KEY_NORM, _BIZ_KEY_NORM], errors="ignore")
        return merged

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _prepare_metric_frame(df: pd.DataFrame) -> pd.DataFrame:
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["store_id", "trans_date", "amount"])
        return d

    @staticmethod
    def _stl_decompose(values: np.ndarray, period: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """STL-style additive decomposition (moving-average trend + seasonal means).

        A lightweight, dependency-free approximation of STL: the trend is a centred
        moving average (edges interpolated), the seasonal component is the mean
        detrended value for each position in the cycle, and the residual is the rest.
        """
        values = np.asarray(values, dtype=float)
        n = len(values)
        if n == 0:
            empty = np.array([], dtype=float)
            return empty, empty, empty

        p = min(period, n // 2)
        if p < 2:
            trend = np.full(n, values.mean())
            seasonal = np.zeros(n)
            residual = values - trend
            return trend, seasonal, residual

        trend = (
            pd.Series(values)
            .rolling(window=p, center=True, min_periods=p)
            .mean()
            .interpolate(limit_direction="both")
            .to_numpy(dtype=float)
        )
        detrended = values - trend
        season_means = np.array([detrended[k::p].mean() for k in range(p)])
        season_means = season_means - season_means.mean()
        seasonal = season_means[np.arange(n) % p]
        residual = values - trend - seasonal
        return trend, seasonal, residual

    # ----------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """One row per store: store_id, recency, frequency, monetary.

        recency   : days from the store's last transaction to now (datetime.now()).
        frequency : average monthly transaction count.
        monetary  : average monthly transaction amount.
        Month count per store = (last - first trans_date).days / 30, at least 1.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        d = self._prepare_metric_frame(df)
        if d.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        grp = (
            d.groupby("store_id", as_index=False)
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
        )
        grp["months"] = ((grp["last_date"] - grp["first_date"]).dt.days / 30.0).clip(lower=1.0)
        grp["recency"] = (now - grp["last_date"]).dt.days.clip(lower=0)
        grp["frequency"] = grp["txn_count"] / grp["months"]
        grp["monetary"] = grp["total_amount"] / grp["months"]
        return grp[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------- decomposition
    def time_series_decomposition(self, df: pd.DataFrame) -> pd.DataFrame:
        """One row per store: store_id, trend, seasonal, residual.

        The store's monthly transaction amount series is decomposed with an STL-style
        method. `trend` is the relative change of the trend component across the
        observed period (positive = growing, negative = declining); `seasonal` and
        `residual` are the latest values of their components.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d = self._prepare_metric_frame(df)
        if d.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        d["month"] = d["trans_date"].dt.to_period("M").dt.to_timestamp()
        monthly = d.groupby(["store_id", "month"], as_index=False)["amount"].sum()

        rows = []
        for store_id, g in monthly.groupby("store_id"):
            idx = pd.date_range(g["month"].min(), g["month"].max(), freq="MS")
            series = (
                g.set_index("month")["amount"]
                .reindex(idx, fill_value=0.0)
                .to_numpy(dtype=float)
            )
            trend, seasonal, residual = self._stl_decompose(series, self.STL_PERIOD)
            first, last = float(trend[0]), float(trend[-1])
            change = (last - first) / max(abs(first), 1e-9)
            change = float(np.clip(change, -10.0, 10.0))
            rows.append(
                {
                    "store_id": store_id,
                    "trend": change,
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        if not rows:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ---------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df: pd.DataFrame, decomp_df: pd.DataFrame) -> pd.DataFrame:
        """One row per store with value_tag.

        - Potential High Value : store is dormant (recency beyond mid threshold) or declining.
        - Growth High Value    : active store with a clearly rising trend.
        - Stable High Value    : active store with a flat trend.
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        base = rfm_df[["store_id", "recency"]].drop_duplicates("store_id")
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]].drop_duplicates("store_id")
        else:
            trend_df = pd.DataFrame({"store_id": [], "trend": []})
        merged = base.merge(trend_df, on="store_id", how="left")

        trend = merged["trend"].fillna(0.0).to_numpy(dtype=float)
        recency = merged["recency"].to_numpy(dtype=float)
        active = recency <= self.thresholds["recency_mid_days"]
        band = self.TREND_BAND

        tags = []
        for is_active, t in zip(active, trend):
            if not is_active:
                tags.append("Potential High Value")
            elif t > band:
                tags.append("Growth High Value")
            elif t >= -band:
                tags.append("Stable High Value")
            else:
                tags.append("Potential High Value")

        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ---------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df: pd.DataFrame) -> pd.DataFrame:
        """Adds R_score, F_score, M_score (1-3, 3 = best) and segment."""
        out = rfm_df.copy()
        t = self.thresholds
        if out.empty:
            for c in ["R_score", "F_score", "M_score"]:
                out[c] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        r = out["recency"].to_numpy(dtype=float)
        f = out["frequency"].to_numpy(dtype=float)
        m = out["monetary"].to_numpy(dtype=float)

        # Recency: smaller is better.
        out["R_score"] = np.select(
            [r <= t["recency_high_days"], r <= t["recency_mid_days"]], [3, 2], default=1
        )
        out["F_score"] = np.select(
            [f >= t["frequency_high"], f >= t["frequency_mid"]], [3, 2], default=1
        )
        out["M_score"] = np.select(
            [m >= t["monetary_high"], m >= t["monetary_mid"]], [3, 2], default=1
        )

        segments = [
            self.SEGMENT_MAP[(bool(rs == 3), bool(fs == 3), bool(ms == 3))]
            for rs, fs, ms in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = segments
        return out

    # ------------------------------------------------------- detail link
    def build_detail_link(self, store_key, store_id, biz_id, trans_date) -> str:
        """Copyable detail-page link with all parameters filled in.

        Format: <base>/store/<store_id>/biz/<biz_id>/date/<YYYY-MM-DD>?store_key=<store_key>
        """
        date_str = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
        sk = normalize_key(store_key)
        sid = normalize_key(store_id)
        bid = normalize_key(biz_id)
        return (
            f"{self.DETAIL_BASE_URL}/store/{sid}/biz/{bid}/date/{date_str}"
            f"?store_key={sk}&store_id={sid}&biz_id={bid}&trans_date={date_str}"
        )

    # --------------------------------------------------------- whole pipeline
    def process_all(self) -> pd.DataFrame:
        """Run the full pipeline; one row per transaction."""
        integrated = self.data_integration()
        if integrated.empty:
            self._processed_df = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self._processed_df.copy()

        metric_src = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_src)
        decomp = self.time_series_decomposition(metric_src)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[["store_id", "segment"]]

        result = (
            integrated.merge(rfm, on="store_id", how="left")
            .merge(seg, on="store_id", how="left")
            .merge(tags, on="store_id", how="left")
        )
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        result["detail_link"] = [
            self.build_detail_link(sk, sid, bid, td)
            for sk, sid, bid, td in zip(
                result["store_key"],
                result["store_id"],
                result["biz_id"],
                result["trans_date"],
            )
        ]

        result = result.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self._processed_df = result
        return result.copy()
