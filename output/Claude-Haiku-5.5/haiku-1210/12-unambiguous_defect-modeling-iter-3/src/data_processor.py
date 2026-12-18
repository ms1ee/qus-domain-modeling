"""Data cleansing, feature engineering, RFM segmentation and STL-based analysis."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat"]
SEASONAL_PERIOD = 12
TREND_CHANGE_RATIO = 0.05

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
SALES_INPUT_COLUMNS = ["store_id", "trans_date", "amount"]

# Key: (R is high, F is high, M is high) where "high" means score 3.
SEGMENT_NAMES = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}

REQUIRED_INPUT = {
    "store": ["store_key", "store_id", "brand_name", "org_path",
              "private_domain_type", "a_value_type", "opening_date"],
    "sales": ["trans_date", "store_key", "amount", "biz_id"],
    "warehouse": ["biz_id", "git_repo"],
}


# ---------------------------------------------------------------------- #
# STL helpers (implemented with numpy only)
# ---------------------------------------------------------------------- #
def _loess_smooth(values, window):
    """Local weighted linear regression (LOESS) with tricube weights."""
    y = np.asarray(values, dtype=float)
    n = y.size
    if n < 3:
        return y.copy()
    k = int(min(n, max(3, window)))
    x = np.arange(n, dtype=float)
    fitted = np.empty(n, dtype=float)
    for i in range(n):
        dist = np.abs(x - x[i])
        idx = np.argsort(dist, kind="stable")[:k]
        d = dist[idx]
        h = d.max() + 1.0
        w = (1.0 - (d / h) ** 3) ** 3
        xc = x[idx] - x[i]
        yc = y[idx]
        sw = w.sum()
        if sw <= 0:
            fitted[i] = y[i]
            continue
        sx = (w * xc).sum()
        sxx = (w * xc * xc).sum()
        sy = (w * yc).sum()
        sxy = (w * xc * yc).sum()
        den = sw * sxx - sx * sx
        if abs(den) < 1e-12 * max(1.0, sw * sxx):
            intercept = sy / sw
        else:
            slope = (sw * sxy - sx * sy) / den
            intercept = (sy - slope * sx) / sw
        fitted[i] = intercept
    return fitted


def _centered_moving_average(values, window):
    x = np.asarray(values, dtype=float)
    w = int(window)
    if w <= 1 or x.size == 0:
        return x.copy()
    left = w // 2
    right = w - 1 - left
    padded = np.pad(x, (left, right), mode="edge")
    return np.convolve(padded, np.ones(w) / w, mode="valid")


def _stl_decompose(values, period=SEASONAL_PERIOD, inner_iterations=2):
    """Simplified STL decomposition returning (trend, seasonal, residual)."""
    y = np.asarray(values, dtype=float)
    n = y.size
    seasonal = np.zeros(n, dtype=float)
    if n == 0:
        return y.copy(), seasonal, y.copy()
    trend_window = max(7, n // 2)

    if n < 3:
        trend = y.copy()
    elif n < 2 * period:
        trend = _loess_smooth(y, trend_window)
    else:
        trend = _loess_smooth(y, trend_window)
        for _ in range(inner_iterations):
            detrended = y - trend
            cycle = np.empty(n, dtype=float)
            for j in range(period):
                pos = np.arange(j, n, period)
                cycle[pos] = _loess_smooth(detrended[pos], 7)
            low_pass = _centered_moving_average(cycle, period)
            seasonal = cycle - low_pass
            trend = _loess_smooth(y - seasonal, trend_window)

    residual = y - trend - seasonal
    return trend, seasonal, residual


# ---------------------------------------------------------------------- #
# Main processor
# ---------------------------------------------------------------------- #
class DataProcessor:
    """Loads simulated tables and runs the cleansing / analysis pipeline."""

    def __init__(self, relevant_private_domain_types=None, rfm_thresholds=None):
        """
        relevant_private_domain_types: private domain types to retain.
        rfm_thresholds: optional dict {'recency': (t3, t2), 'frequency': (t3, t2),
            'monetary': (t3, t2)} of industry thresholds. For recency (days,
            lower is better) score 3 if value <= t3, 2 if <= t2, else 1. For
            frequency / monetary (higher is better) score 3 if value >= t3,
            2 if >= t2, else 1. When not given, tertile quantiles are used.
        """
        self._relevant_types = list(
            relevant_private_domain_types or RELEVANT_PRIVATE_DOMAIN_TYPES
        )
        self._rfm_thresholds = dict(rfm_thresholds) if rfm_thresholds else {}
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self._check_columns(store_df, REQUIRED_INPUT["store"], "store")
        self._check_columns(sales_df, REQUIRED_INPUT["sales"], "sales")
        self._check_columns(warehouse_df, REQUIRED_INPUT["warehouse"], "warehouse")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    @staticmethod
    def _check_columns(df, required, name):
        if df is None:
            raise ValueError(f"{name} table is None")
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{name} table is missing columns: {missing}")

    def _ensure_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Integration, cleansing, deduplication and filtering
    # ------------------------------------------------------------------ #
    def data_integration(self):
        self._ensure_loaded()
        store = self._store_df.copy()
        sales = self._sales_df.copy()
        warehouse = self._warehouse_df.copy()

        # Missing value handling for the store dimension table.
        store["brand_name"] = store["brand_name"].replace("", np.nan)
        store["brand_name"] = store["brand_name"].fillna(DEFAULT_BRAND)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store.drop_duplicates(subset=["store_key"])

        # Missing value handling for the sales detail table.
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.loc[sales["amount"].notna() & sales["trans_date"].notna()].copy()

        warehouse = warehouse.drop_duplicates(subset=["biz_id"])

        # Multi-table join: store_key (store <-> sales), biz_id (sales <-> warehouse).
        df = sales.merge(store, on="store_key", how="inner")
        df = df.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering.
        valid = (df["amount"] > 0) & (df["trans_date"] >= df["opening_date"])
        df = df.loc[valid].copy()

        # Deduplication on composite key, keeping the latest record.
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        # Conditional filtering: high-value stores with relevant private domain types.
        keep = (df["a_value_type"] == HIGH_VALUE_TYPE) & df["private_domain_type"].isin(
            self._relevant_types
        )
        df = df.loc[keep]
        df = df.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return df

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    @staticmethod
    def _prepare_sales(df):
        missing = [c for c in SALES_INPUT_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"input is missing columns: {missing}")
        data = df[SALES_INPUT_COLUMNS].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        return data.reset_index(drop=True)

    def calculate_rfm_metrics(self, df):
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (pd.Timestamp(datetime.now()) - agg["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"].values,
                "recency": recency.astype(int).values,
                "frequency": (agg["txn_count"] / months).astype(float).values,
                "monetary": (agg["total_amount"] / months).astype(float).values,
            }
        )
        return result[RFM_COLUMNS]

    # ------------------------------------------------------------------ #
    # STL time-series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data["month"] = data["trans_date"].dt.to_period("M")
        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum()
            months = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(months, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = _stl_decompose(series, SEASONAL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    # Net change of the trend component over the observed period.
                    "trend": float(trend[-1] - trend[0]) if trend.size > 1 else 0.0,
                    "seasonal": float(seasonal[-1]) if seasonal.size else 0.0,
                    "residual": float(residual[-1]) if residual.size else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------ #
    # High-value attribute labels
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        merged["trend"] = merged["trend"].fillna(0.0)
        base = merged["monetary"].abs().replace(0, np.nan)
        ratio = (merged["trend"] / base).fillna(0.0).to_numpy(dtype=float)

        tags = np.where(
            ratio > TREND_CHANGE_RATIO,
            "Growth High Value",
            np.where(ratio < -TREND_CHANGE_RATIO, "Potential High Value", "Stable High Value"),
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def _score(self, values, key, higher_is_better):
        v = pd.to_numeric(pd.Series(values), errors="coerce").fillna(0.0).to_numpy(dtype=float)
        if v.size == 0:
            return np.empty(0, dtype=int)
        if key in self._rfm_thresholds:
            bound3, bound2 = self._rfm_thresholds[key]
        elif higher_is_better:
            bound3, bound2 = np.quantile(v, 2 / 3), np.quantile(v, 1 / 3)
        else:
            bound3, bound2 = np.quantile(v, 1 / 3), np.quantile(v, 2 / 3)

        if higher_is_better:
            score = np.where(v >= bound3, 3, np.where(v >= bound2, 2, 1))
        else:
            score = np.where(v <= bound3, 3, np.where(v <= bound2, 2, 1))
        return score.astype(int)

    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy()
        out["R_score"] = self._score(out["recency"], "recency", higher_is_better=False)
        out["F_score"] = self._score(out["frequency"], "frequency", higher_is_better=True)
        out["M_score"] = self._score(out["monetary"], "monetary", higher_is_better=True)

        r_high = (out["R_score"] == 3).to_numpy()
        f_high = (out["F_score"] == 3).to_numpy()
        m_high = (out["M_score"] == 3).to_numpy()
        out["segment"] = [
            SEGMENT_NAMES[(bool(r), bool(f), bool(m))]
            for r, f, m in zip(r_high, f_high, m_high)
        ]
        return out

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        integrated = self.data_integration()
        out_columns = list(integrated.columns) + [
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
        ]
        if integrated.empty:
            return pd.DataFrame(columns=out_columns)

        sales_part = integrated[SALES_INPUT_COLUMNS]
        rfm = self.calculate_rfm_metrics(sales_part)
        decomp = self.time_series_decomposition(sales_part)
        tags = self.generate_value_tags(rfm, decomp)
        segments = self.rfm_segmentation(rfm)

        result = integrated.merge(rfm, on="store_id", how="left")
        result = result.merge(segments[["store_id", "segment"]], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/"
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        result = result.reset_index(drop=True)
        return result[out_columns]
