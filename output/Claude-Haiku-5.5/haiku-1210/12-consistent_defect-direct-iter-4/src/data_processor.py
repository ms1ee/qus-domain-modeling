"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPE = "High"
ALLOWED_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
DEFAULT_BRAND = "Unknown Brand"
STL_PERIOD = 12

# Configurable industry thresholds.
# Score 3 = high tier, 2 = medium tier, 1 = low tier.
DEFAULT_RFM_THRESHOLDS = {
    # recency in weeks: <= high -> 3, <= mid -> 2, else 1 (smaller is better)
    "recency_weeks": {"high": 4, "mid": 12},
    # average monthly transaction count: >= high -> 3, >= mid -> 2, else 1
    "frequency": {"high": 4, "mid": 2},
    # average monthly transaction amount: >= high -> 3, >= mid -> 2, else 1
    "monetary": {"high": 20000.0, "mid": 8000.0},
}

# (R_score, F_score, M_score) -> segment; a dimension is "high" only at score 3.
SEGMENT_MAP = {
    (3, 3, 3): "High-Value Customer",
    (1, 3, 3): "Important Retention Customer",
    (3, 1, 3): "Important Development Customer",
    (1, 1, 3): "Important Recovery Customer",
    (3, 3, 1): "General Value Customer",
    (1, 3, 1): "General Retained Customer",
    (3, 1, 1): "General Development Customer",
    (1, 1, 1): "General New Customer",
}

VALUE_TAG_GROWTH = "Growth High Value"
VALUE_TAG_STABLE = "Stable High Value"
VALUE_TAG_POTENTIAL = "Potential High Value"

PROCESSED_COLUMNS = [
    "store_key",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "biz_id",
    "trans_date",
    "amount",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _centered_ma_2xp(values, period):
    """Centered 2 x period moving average (classical STL trend filter)."""
    s = pd.Series(values, dtype=float)
    ma1 = s.rolling(window=period, center=True).mean()
    ma2 = ma1.rolling(window=2).mean().shift(-1)
    return ma2.bfill().ffill().to_numpy()


def _stl_like_decompose(y, period=STL_PERIOD, n_iter=2):
    """Simplified STL decomposition (pandas/numpy only).

    Returns the latest (trend, seasonal, residual) values as floats.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return 0.0, 0.0, 0.0

    seasonal = np.zeros(n)
    if n < 2 * period:
        window = max(1, min(period, n))
        trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()
    else:
        trend = _centered_ma_2xp(y, period)
        for _ in range(n_iter):
            detrended = y - trend
            cycle = np.zeros(period)
            for k in range(period):
                cycle[k] = detrended[k::period].mean()
            cycle = cycle - cycle.mean()
            seasonal = cycle[np.arange(n) % period]
            trend = _centered_ma_2xp(y - seasonal, period)

    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Loads simulated tables, cleanses them and computes store analytics."""

    def __init__(self, thresholds=None):
        self.thresholds = {k: dict(v) for k, v in DEFAULT_RFM_THRESHOLDS.items()}
        if thresholds:
            for key, value in thresholds.items():
                if key in self.thresholds and isinstance(value, dict):
                    self.thresholds[key].update(value)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: missing brand fill and conditional filtering
        stores = self.store_df.copy()
        stores["brand_name"] = (
            stores["brand_name"]
            .replace("", np.nan)
            .fillna(DEFAULT_BRAND)
        )
        stores = stores[
            (stores["a_value_type"] == HIGH_VALUE_TYPE)
            & (stores["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES))
        ].copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        # Sales detail: type normalisation and NULL amount removal
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        # Warehouse information
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])

        # Multi-table join: store_key (store <-> sales), biz_id (sales <-> warehouse)
        df = sales.merge(stores, on="store_key", how="inner")
        df = df.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering: amount <= 0 or trans_date before store opening date
        df = df[df["amount"] > 0]
        opening_ok = (df["trans_date"] >= df["opening_date"]) | df["opening_date"].isna()
        df = df[opening_ok]

        # Deduplication on biz_id + trans_date + store_id, keep latest (desc sort, first row)
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        df = df.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return df

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Per-store recency (days), frequency (avg monthly txns), monetary (avg monthly amount)."""
        now = datetime.now()
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        g = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        g["recency"] = (now - g["last_date"]).dt.days
        months = ((g["last_date"] - g["first_date"]).dt.days / 30.0).clip(lower=1.0)
        g["frequency"] = g["txn_count"] / months
        g["monetary"] = g["total_amount"] / months
        return g[["store_id", "recency", "frequency", "monetary"]].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """STL-style decomposition of the store's monthly transaction amount."""
        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        rows = []
        for store_id, grp in d.groupby("store_id"):
            monthly = (
                grp.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .sum()
                .fillna(0.0)
            )
            trend, seasonal, residual = _stl_like_decompose(monthly.to_numpy(), STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=["store_id", "trend", "seasonal", "residual"])

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary level with STL trend to derive value_tag."""
        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        monetary = merged["monetary"].astype(float)
        trend = merged["trend"].astype(float)
        base = monetary.where(monetary > 0, np.nan)
        ratio = (trend / base).to_numpy()

        growth = ratio >= 1.10
        stable = (ratio >= 0.90) & (ratio < 1.10)
        value_tag = np.select(
            [growth, stable],
            [VALUE_TAG_GROWTH, VALUE_TAG_STABLE],
            default=VALUE_TAG_POTENTIAL,
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": value_tag})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 and map the 8 combinations to segment names."""
        out = rfm_df.copy().reset_index(drop=True)
        t = self.thresholds

        weeks = out["recency"].astype(float) / 7.0
        r_hi = t["recency_weeks"]["high"]
        r_mid = t["recency_weeks"]["mid"]
        out["R_score"] = np.select(
            [weeks <= r_hi, weeks <= r_mid], [3, 2], default=1
        ).astype(int)

        freq = out["frequency"].astype(float)
        out["F_score"] = np.select(
            [freq >= t["frequency"]["high"], freq >= t["frequency"]["mid"]],
            [3, 2],
            default=1,
        ).astype(int)

        mon = out["monetary"].astype(float)
        out["M_score"] = np.select(
            [mon >= t["monetary"]["high"], mon >= t["monetary"]["mid"]],
            [3, 2],
            default=1,
        ).astype(int)

        segments = [
            SEGMENT_MAP[(int(r), int(f), int(m))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        out["segment"] = pd.Series(segments, index=out.index, dtype=object)
        return out

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the complete pipeline; returns one row per transaction."""
        data = self.data_integration()
        if data.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        base = data[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_info = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = data.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result.reset_index(drop=True)
