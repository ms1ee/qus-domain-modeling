"""Data integration, cleansing, RFM metrics, STL-style decomposition and segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High Value", "High")
ALLOWED_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
UNKNOWN_BRAND = "Unknown Brand"

# Fixed industry-style thresholds (used when mode == "fixed").
# Recency: lower is better (days since last transaction).
# Frequency: average monthly transactions, higher is better.
# Monetary: average monthly transaction amount, higher is better.
RFM_THRESHOLDS = {
    "recency_days": {"high": 90, "medium": 180},
    "frequency": {"high": 0.5, "medium": 0.2},
    "monetary": {"high": 1000.0, "medium": 300.0},
}

# Segmentation configuration.
#   mode "quantile": tiers are cut at the given quantiles of the input RFM table
#                    (default, data-driven tertiles: high / medium / low).
#   mode "fixed":    tiers use RFM_THRESHOLDS.
RFM_SEGMENT_CONFIG = {
    "mode": "quantile",
    "quantiles": (1.0 / 3.0, 2.0 / 3.0),
    "fixed": RFM_THRESHOLDS,
}

# Key: (R is high, F is high, M is high)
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
SEGMENT_COLUMNS = ["R_score", "F_score", "M_score", "segment"]


def _fixed_tier_score(values, high, medium, lower_is_better=False):
    v = np.asarray(values, dtype=float)
    if lower_is_better:
        return np.where(v <= high, 3, np.where(v <= medium, 2, 1)).astype(int)
    return np.where(v >= high, 3, np.where(v >= medium, 2, 1)).astype(int)


def _quantile_cuts(values):
    series = pd.Series(np.asarray(values, dtype=float)).dropna()
    q_low, q_high = RFM_SEGMENT_CONFIG["quantiles"]
    if series.empty:
        return 0.0, 0.0
    return float(series.quantile(q_low)), float(series.quantile(q_high))


def _stl_last_components(values, months):
    """Additive STL-style decomposition (numpy/pandas only).

    The LOESS smoother of full STL is approximated by a centered moving average,
    and the seasonal component is the mean detrended value per seasonal position.
    Returns (trend, seasonal, residual) at the latest observation.
    """
    n = len(values)
    if n == 0:
        return 0.0, 0.0, 0.0
    if n < 4:
        trend = float(np.mean(values))
        return trend, 0.0, float(values[-1] - trend)

    period = 12 if n >= 24 else n // 2
    trend = pd.Series(values).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
    detrended = values - trend

    if period == 12:
        pos = (np.asarray(months) - 1) % 12
    else:
        pos = np.arange(n) % period

    seasonal_pos = np.zeros(period)
    for p in range(period):
        mask = pos == p
        seasonal_pos[p] = detrended[mask].mean() if mask.any() else 0.0
    seasonal_pos -= seasonal_pos.mean()
    seasonal = seasonal_pos[pos]
    residual = values - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Runs the cleansing, feature engineering and segmentation pipeline."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._check_loaded()

        # Store dimension: fill brand names and keep only qualifying stores.
        store = self._store_df.copy()
        brand = store["brand_name"].astype("object")
        blank = brand.isna() | brand.astype(str).str.strip().eq("")
        store["brand_name"] = brand.mask(blank, UNKNOWN_BRAND)
        store = store[
            store["a_value_type"].isin(HIGH_VALUE_TYPES)
            & store["private_domain_type"].isin(ALLOWED_PRIVATE_DOMAIN_TYPES)
        ].copy()
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")

        # Sales detail: type conversion, null removal, outlier filtering.
        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])
        sales = sales[sales["amount"] > 0]
        if "store_id" not in sales.columns:
            id_map = self._store_df.set_index("store_key")["store_id"]
            sales["store_id"] = sales["store_key"].map(id_map)

        # Join store dimension via store_key.
        merged = sales.merge(store.drop(columns=["store_id"]), on="store_key", how="inner")
        # Remove transactions earlier than store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Join warehouse information via biz_id.
        wh = self._warehouse_df[["biz_id", "git_repo"]].drop_duplicates(subset=["biz_id"])
        merged = merged.merge(wh, on="biz_id", how="inner")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        merged = merged.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        return merged

    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)

        agg = data.groupby("store_id").agg(
            last=("trans_date", "max"),
            first=("trans_date", "min"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        )
        now = pd.Timestamp(datetime.now())
        recency = (now - agg["last"]).dt.days.clip(lower=0).astype(int)
        months = np.maximum((agg["last"] - agg["first"]).dt.days / 30.0, 1.0)
        frequency = agg["txn_count"].to_numpy(dtype=float) / months.to_numpy(dtype=float)
        monetary = agg["total_amount"].to_numpy(dtype=float) / months.to_numpy(dtype=float)

        return pd.DataFrame({
            "store_id": agg.index.to_numpy(),
            "recency": recency.to_numpy(),
            "frequency": frequency,
            "monetary": monetary,
        })[RFM_COLUMNS].reset_index(drop=True)

    def time_series_decomposition(self, df):
        """One row per store: latest trend, seasonal and residual of monthly transaction amounts."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = grp.set_index("trans_date").sort_index()["amount"].resample("MS").sum()
            values = monthly.to_numpy(dtype=float)
            months = monthly.index.month.to_numpy()
            trend, seasonal, residual = _stl_last_components(values, months)
            rows.append({
                "store_id": store_id,
                "trend": trend,
                "seasonal": seasonal,
                "residual": residual,
            })
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    def generate_value_tags(self, rfm_df, decomp_df):
        """Value tag per store from the STL trend relative to the average monthly amount."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)
        base = rfm_df[["store_id", "monetary"]].reset_index(drop=True)
        if decomp_df is not None and not decomp_df.empty:
            trend_map = decomp_df.set_index("store_id")["trend"]
            trend = base["store_id"].map(trend_map).to_numpy(dtype=float)
        else:
            trend = np.full(len(base), np.nan)
        monetary = base["monetary"].to_numpy(dtype=float)
        trend = np.where(np.isnan(trend), monetary, trend)
        safe_monetary = np.where(monetary > 0, monetary, np.nan)
        ratio = trend / safe_monetary
        ratio = np.where(np.isnan(ratio), 1.0, ratio)
        tags = np.select(
            [ratio >= 1.05, ratio < 0.95],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags})

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3, 3 = best tier) and the combined segment label."""
        out = rfm_df.copy().reset_index(drop=True)
        if out.empty:
            for col in SEGMENT_COLUMNS:
                out[col] = pd.Series(dtype=object if col == "segment" else int)
            return out

        rec = out["recency"].to_numpy(dtype=float)
        freq = out["frequency"].to_numpy(dtype=float)
        mon = out["monetary"].to_numpy(dtype=float)

        if RFM_SEGMENT_CONFIG["mode"] == "fixed":
            r = RFM_SEGMENT_CONFIG["fixed"]["recency_days"]
            f = RFM_SEGMENT_CONFIG["fixed"]["frequency"]
            m = RFM_SEGMENT_CONFIG["fixed"]["monetary"]
            r_score = _fixed_tier_score(rec, r["high"], r["medium"], lower_is_better=True)
            f_score = _fixed_tier_score(freq, f["high"], f["medium"])
            m_score = _fixed_tier_score(mon, m["high"], m["medium"])
        else:
            r_low, r_high = _quantile_cuts(rec)
            f_low, f_high = _quantile_cuts(freq)
            m_low, m_high = _quantile_cuts(mon)
            r_score = np.where(rec <= r_low, 3, np.where(rec <= r_high, 2, 1)).astype(int)
            f_score = np.where(freq >= f_high, 3, np.where(freq >= f_low, 2, 1)).astype(int)
            m_score = np.where(mon >= m_high, 3, np.where(mon >= m_low, 2, 1)).astype(int)

        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score
        out["segment"] = [
            SEGMENT_MAP[(int(rs) == 3, int(fs) == 3, int(ms) == 3)]
            for rs, fs, ms in zip(r_score, f_score, m_score)
        ]
        return out

    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        result_columns = list(integrated.columns) + [
            "recency", "frequency", "monetary", "R_score", "F_score", "M_score",
            "segment", "value_tag", "detail_link",
        ]
        if integrated.empty:
            return pd.DataFrame(columns=result_columns)

        base = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = ["store_id", "recency", "frequency", "monetary"] + SEGMENT_COLUMNS
        result = integrated.merge(seg[seg_cols], on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result.reset_index(drop=True)
