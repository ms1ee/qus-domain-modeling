"""Data cleansing, feature engineering, RFM segmentation and pipeline for high-value stores."""

import copy
from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"

# Configurable industry-style thresholds.
# Recency: days since last transaction (lower is better).
# Frequency: average transactions per month (higher is better).
# Monetary: average monthly transaction amount (higher is better).
DEFAULT_RFM_THRESHOLDS = {
    "recency_days": {"high": 90, "medium": 180},
    "frequency": {"high": 1.0, "medium": 0.5},
    "monetary": {"high": 2000.0, "medium": 800.0},
}

# Relative margin used to decide "Growth" / "Stable" high-value tags.
VALUE_TAG_MARGIN = 0.05

# Key: (R is high, F is high, M is high) where "high" means score 3.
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

RESULT_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]


def _score_higher_better(values, high, medium):
    values = np.asarray(values, dtype=float)
    return np.select([values >= high, values >= medium], [3, 2], default=1).astype(int)


def _score_lower_better(values, high, medium):
    values = np.asarray(values, dtype=float)
    return np.select([values <= high, values <= medium], [3, 2], default=1).astype(int)


def _stl_like_decompose(y):
    """Simplified STL-style decomposition returning the latest (trend, seasonal, residual).

    Trend is a centred moving average (Loess smoothing is approximated by a
    moving average because only pandas and numpy are available), seasonal is the
    mean detrended value per seasonal phase (centred), residual is the remainder.
    """
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 4:
        trend = float(np.mean(y))
        return trend, 0.0, float(y[-1] - trend)

    period = 12 if n >= 24 else max(2, n // 2)
    trend_arr = pd.Series(y).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
    detrended = y - trend_arr
    phase = np.arange(n) % period
    seasonal_means = np.array(
        [detrended[phase == p].mean() if np.any(phase == p) else 0.0 for p in range(period)]
    )
    seasonal_means = seasonal_means - seasonal_means.mean()
    seasonal_arr = seasonal_means[phase]
    residual_arr = y - trend_arr - seasonal_arr
    return float(trend_arr[-1]), float(seasonal_arr[-1]), float(residual_arr[-1])


class DataProcessor:
    """Loads simulated tables, cleanses and joins them, and computes analytics features."""

    def __init__(self, thresholds=None, relevant_private_domain_types=None):
        self.thresholds = copy.deepcopy(DEFAULT_RFM_THRESHOLDS)
        if thresholds:
            for key, value in thresholds.items():
                if isinstance(value, dict) and key in self.thresholds:
                    self.thresholds[key].update(value)
                else:
                    self.thresholds[key] = value
        # None means: relevant types are not restricted (every private domain type is kept).
        self.relevant_types = (
            list(relevant_private_domain_types) if relevant_private_domain_types is not None else None
        )
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.integrated_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.integrated_df = None
        self.processed_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data not loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Extraction and integration
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join the loaded tables and apply the high-value store filter.

        Store dimension is joined to the sales detail via store_key, and the sales
        detail is joined to the warehouse information via biz_id. Returns the joined
        rows with all columns of the loaded tables.
        """
        self._check_loaded()

        # Store dimension: fill missing brand names and keep high-value stores
        # whose private domain type is one of the relevant types.
        store = self.store_df.copy()
        brand = store["brand_name"].astype("object")
        brand_missing = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.where(~brand_missing, DEFAULT_BRAND_NAME)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        relevant = (
            self.relevant_types
            if self.relevant_types is not None
            else store["private_domain_type"].dropna().unique().tolist()
        )
        mask = store["a_value_type"].eq(HIGH_VALUE_TYPE) & store["private_domain_type"].isin(relevant)
        store = store.loc[mask].copy()

        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")

        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"]).copy()

        # Multi-table join: store_key (store <-> sales), biz_id (sales <-> warehouse).
        merged = sales.merge(store, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="inner")
        result = merged.reset_index(drop=True)
        self.integrated_df = result
        return result

    # ------------------------------------------------------------------ #
    # Cleansing and deduplication
    # ------------------------------------------------------------------ #
    def _cleanse(self, df):
        """Remove NULL/non-positive amounts, pre-opening transactions, and duplicates."""
        if df is None or df.empty:
            return df.copy() if df is not None else df
        out = df.copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"], errors="coerce")
        out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
        out = out.dropna(subset=["amount", "trans_date"])
        out = out.loc[out["amount"] > 0]
        out = out.dropna(subset=["opening_date"])
        out = out.loc[out["trans_date"] >= out["opening_date"]]

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary.

        recency: days from the store's last transaction to now.
        frequency: average monthly transaction count.
        monetary: average monthly transaction amount.
        Months = max((last - first).days / 30, 1).
        """
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=columns)

        grp = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((grp["last_date"] - grp["first_date"]).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())

        result = pd.DataFrame(
            {
                "store_id": grp["store_id"],
                "recency": (now - grp["last_date"]).dt.days.astype(float),
                "frequency": grp["txn_count"].astype(float) / months,
                "monetary": grp["total_amount"].astype(float) / months,
            }
        )
        return result[columns].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Time-series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount series.

        Returns one row per store with the latest trend, seasonal and residual values.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = g.groupby(g["trans_date"].dt.to_period("M"))["amount"].sum()
            full_range = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_range, fill_value=0.0).astype(float).to_numpy()
            trend, seasonal, residual = _stl_like_decompose(series)
            rows.append(
                {"store_id": store_id, "trend": trend, "seasonal": seasonal, "residual": residual}
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store with value_tag derived from RFM and STL trend."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan

        trend = base["trend"].fillna(0.0).to_numpy(dtype=float)
        monetary = base["monetary"].fillna(0.0).to_numpy(dtype=float)

        growth = trend > monetary * (1 + VALUE_TAG_MARGIN)
        stable = (trend >= monetary * (1 - VALUE_TAG_MARGIN)) & (trend > 0) & ~growth
        tags = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags}, columns=columns)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and the 8-type segment column."""
        out = rfm_df.copy().reset_index(drop=True)
        t = self.thresholds
        out["R_score"] = _score_lower_better(
            out["recency"], t["recency_days"]["high"], t["recency_days"]["medium"]
        )
        out["F_score"] = _score_higher_better(
            out["frequency"], t["frequency"]["high"], t["frequency"]["medium"]
        )
        out["M_score"] = _score_higher_better(
            out["monetary"], t["monetary"]["high"], t["monetary"]["medium"]
        )
        segments = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = pd.Series(segments, index=out.index, dtype="object")
        return out

    # ------------------------------------------------------------------ #
    # Full pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        joined = self.data_integration()
        integrated = self._cleanse(joined)
        final_columns = list(integrated.columns) + [
            c for c in RESULT_EXTRA_COLUMNS if c not in integrated.columns
        ]
        if integrated.empty:
            self.processed_df = pd.DataFrame(columns=final_columns)
            return self.processed_df.copy()

        txn = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(txn)
        rfm_seg = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(txn)
        tags = self.generate_value_tags(rfm_seg, decomp)

        store_info = rfm_seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = integrated.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        # Repository URI referring to the warehouse (git_repo, business group code),
        # the store (store_key, store_id) and the transaction date:
        # git://<git_repo>/<biz_id>/<store_key>/<store_id>/<YYYY-MM-DD>
        result["detail_link"] = (
            "git://"
            + result["git_repo"].astype(str)
            + "/"
            + result["biz_id"].astype(str)
            + "/"
            + result["store_key"].astype(str)
            + "/"
            + result["store_id"].astype(str)
            + "/"
            + date_str
        )
        result = result[final_columns].reset_index(drop=True)
        self.processed_df = result
        return result.copy()
