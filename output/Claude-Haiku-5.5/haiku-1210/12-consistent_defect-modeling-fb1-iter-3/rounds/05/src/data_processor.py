"""Data cleansing, feature engineering, RFM segmentation and STL-style decomposition."""

from datetime import datetime
from decimal import Decimal

import numpy as np
import pandas as pd


def _to_float_series(series):
    """Convert a Series of numbers (incl. Decimal objects) to float, NaN when invalid."""
    values = []
    for v in series:
        try:
            if v is None or (not isinstance(v, (int, float, Decimal, np.number)) and pd.isna(v)):
                values.append(np.nan)
            elif isinstance(v, float) and np.isnan(v):
                values.append(np.nan)
            else:
                values.append(float(v))
        except (TypeError, ValueError):
            values.append(np.nan)
    return pd.Series(values, index=series.index, dtype=float)


class DataProcessor:
    """Runs the analytics pipeline on the loaded store, sales and warehouse tables."""

    VALID_VALUE_TYPES = ("High",)
    VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
    DEFAULT_BRAND_NAME = "Unknown Brand"
    DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]
    STL_PERIOD = 12

    # Configurable RFM thresholds (score 3 = high tier, 2 = medium, 1 = low).
    # Recency is compared in weeks since the last transaction.
    DEFAULT_THRESHOLDS = {
        "recency_high_weeks": 4.0,
        "recency_mid_weeks": 12.0,
        "frequency_high": 4.0,
        "frequency_mid": 2.0,
        "monetary_high": 5000.0,
        "monetary_mid": 1000.0,
    }

    # Keys are (R is high, F is high, M is high).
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

    PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]

    def __init__(self, thresholds=None):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None
        self.thresholds = dict(self.DEFAULT_THRESHOLDS)
        if thresholds:
            self.thresholds.update(thresholds)

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        if store_df is None or sales_df is None or warehouse_df is None:
            raise ValueError("store_df, sales_df and warehouse_df must all be provided")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.processed_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("load_data must be called before processing")

    # ------------------------------------------------- integration and cleansing
    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: fill missing brand names, keep high-value stores only.
        stores = self.store_df.copy()
        brand = stores["brand_name"].where(stores["brand_name"].notna(), "").astype(str).str.strip()
        brand = brand.where(brand != "", self.DEFAULT_BRAND_NAME)
        stores["brand_name"] = brand
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        value_ok = stores["a_value_type"].astype(str).str.strip().isin(self.VALID_VALUE_TYPES)
        domain_ok = stores["private_domain_type"].astype(str).str.strip().isin(
            self.VALID_PRIVATE_DOMAIN_TYPES
        )
        stores = stores.loc[value_ok & domain_ok].copy()

        # Sales detail: remove NULL amounts, non-positive amounts and bad dates.
        sales = self.sales_df.copy()
        sales["amount"] = _to_float_series(sales["amount"])
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        valid = sales["amount"].notna() & sales["trans_date"].notna() & (sales["amount"] > 0)
        sales = sales.loc[valid].copy()

        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])

        # Join store dimension via store_key and warehouse via biz_id.
        df = sales.merge(stores, on="store_key", how="inner")
        # Remove transactions earlier than the store opening date.
        df = df.loc[df["trans_date"] >= df["opening_date"]].copy()
        df = df.merge(warehouse, on="biz_id", how="inner")

        if df.empty:
            return df.reset_index(drop=True)

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record
        # (sorted by trans_date descending, first row kept).
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=self.DEDUP_KEYS, keep="first")
        df = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return df.reset_index(drop=True)

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = _to_float_series(d["amount"])
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=cols)

        agg = d.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        now = pd.Timestamp(datetime.now())
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0)

        out = pd.DataFrame(
            {
                "store_id": agg["store_id"].values,
                "recency": recency.astype(int).values,
                "frequency": (agg["txn_count"].astype(float) / months).astype(float).values,
                "monetary": (agg["total_amount"].astype(float) / months).astype(float).values,
            }
        )
        return out.reset_index(drop=True)

    # ------------------------------------------------- time-series decomposition
    @staticmethod
    def _loess(x, y, span):
        """Local linear LOESS smoother with tricube weights (numpy only)."""
        n = len(y)
        span = int(max(2, min(span, n)))
        fitted = np.empty(n, dtype=float)
        for i in range(n):
            dist = np.abs(x - x[i])
            h = np.partition(dist, span - 1)[span - 1]
            h = max(float(h), 1e-9)
            u = dist / h
            w = np.where(u < 1.0, (1.0 - u ** 3) ** 3, 0.0)
            sw = w.sum()
            if sw <= 0:
                fitted[i] = y[i]
                continue
            xc = x - x[i]
            swx = (w * xc).sum()
            swy = (w * y).sum()
            swxx = (w * xc * xc).sum()
            swxy = (w * xc * y).sum()
            det = sw * swxx - swx * swx
            if abs(det) < 1e-12:
                fitted[i] = swy / sw
            else:
                fitted[i] = (swy * swxx - swx * swxy) / det
        return fitted

    def _decompose_series(self, y):
        """Simplified STL decomposition returning (trend, seasonal, residual)."""
        n = y.size
        if n == 1:
            return y.copy(), np.zeros(1), np.zeros(1)

        x = np.arange(n, dtype=float)
        period = self.STL_PERIOD if n >= 2 * self.STL_PERIOD else None

        if period is None:
            span = min(n, max(3, n // 2))
            trend = self._loess(x, y, span)
            seasonal = np.zeros(n)
            return trend, seasonal, y - trend - seasonal

        trend = np.zeros(n)
        seasonal = np.zeros(n)
        trend_span = min(n, max(period + 1, 7))
        for _ in range(2):  # inner loop iterations
            detrended = y - trend
            cycle = np.zeros(n)
            for p in range(period):  # cycle-subseries smoothing
                idx = np.arange(p, n, period)
                sub_x = np.arange(idx.size, dtype=float)
                cycle[idx] = self._loess(sub_x, detrended[idx], min(idx.size, 7))
            low = pd.Series(cycle).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
            seasonal = cycle - low
            trend = self._loess(x, y - seasonal, trend_span)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = _to_float_series(d["amount"])
        d = d.dropna(subset=["trans_date", "amount"])

        records = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            y = monthly.to_numpy(dtype=float)
            if y.size == 0:
                continue
            trend, seasonal, residual = self._decompose_series(y)
            records.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(records, columns=cols)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "recency", "monetary"]].copy()
        base["monetary"] = _to_float_series(base["monetary"])
        if decomp_df is not None and not decomp_df.empty and "trend" in decomp_df.columns:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan
        base["trend"] = base["trend"].fillna(base["monetary"])

        monetary = base["monetary"].to_numpy(dtype=float)
        trend = base["trend"].to_numpy(dtype=float)
        recency = base["recency"].to_numpy(dtype=float)
        ratio = np.divide(trend, monetary, out=np.zeros(len(base)), where=monetary > 0)

        growth = (ratio >= 1.0) & (recency <= 30)
        stable = (ratio >= 0.8) & (recency <= 90)
        base["value_tag"] = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return base[cols].reset_index(drop=True)

    # ------------------------------------------------------- RFM segmentation
    def rfm_segmentation(self, rfm_df):
        cols = ["store_id", "recency", "frequency", "monetary", "R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        df = rfm_df.copy()
        t = self.thresholds
        weeks = df["recency"].astype(float) / 7.0
        freq = _to_float_series(df["frequency"])
        mon = _to_float_series(df["monetary"])

        df["R_score"] = np.select(
            [weeks <= t["recency_high_weeks"], weeks <= t["recency_mid_weeks"]], [3, 2], default=1
        ).astype(int)
        df["F_score"] = np.select(
            [freq >= t["frequency_high"], freq >= t["frequency_mid"]], [3, 2], default=1
        ).astype(int)
        df["M_score"] = np.select(
            [mon >= t["monetary_high"], mon >= t["monetary_mid"]], [3, 2], default=1
        ).astype(int)

        keys = [
            (bool(r == 3), bool(f == 3), bool(m == 3))
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        df["segment"] = [self.SEGMENT_MAP[k] for k in keys]
        return df.reset_index(drop=True)

    def segment_statistics(self, processed_df=None):
        """Store count share and amount contribution share per segment type."""
        cols = ["segment", "store_count", "store_share", "amount_total", "amount_contribution_share"]
        df = self.processed_df if processed_df is None else processed_df
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        total_stores = df["store_id"].nunique()
        total_amount = float(_to_float_series(df["amount"]).sum())
        work = df.copy()
        work["amount"] = _to_float_series(work["amount"])
        stats = (
            work.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_total=("amount", "sum"))
            .reset_index()
        )
        stats["store_share"] = stats["store_count"] / float(total_stores)
        stats["amount_contribution_share"] = (
            stats["amount_total"] / total_amount if total_amount != 0 else 0.0
        )
        stats = stats.sort_values("store_share", ascending=False).reset_index(drop=True)
        return stats[cols]

    # ---------------------------------------------------------- full pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        joined = self.data_integration()
        base_cols = list(joined.columns)
        out_cols = base_cols + self.PROCESSED_EXTRA_COLUMNS

        if joined.empty:
            self.processed_df = pd.DataFrame(columns=out_cols)
            return self.processed_df.copy()

        rfm_input = joined[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = joined.merge(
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
        result = result[out_cols].sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        self.processed_df = result.reset_index(drop=True)
        return self.processed_df.copy()
