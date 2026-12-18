"""Data cleansing, feature engineering, RFM segmentation and STL-style decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_LABEL = "High Value"
DEFAULT_BRAND = "Unknown Brand"
RELEVANT_DOMAIN_TYPES = ("Mini Program", "Official Account", "Enterprise WeChat")

# (R_score, F_score, M_score) -> segment name. Score 3 = high tier.
SEGMENT_MAP = {
    (3, 3, 3): "High-Value Customer",
    (1, 3, 3): "Important Retention Customer",
    (3, 1, 3): "Important Development Customer",
    (1, 1, 3): "Important Recovery Customer",
    (3, 3, 1): "General Value Customer",
    (1, 3, 1): "General Retained Customer",
    (3, 1, 1): "General New Customer",
    (1, 1, 1): "General Development Customer",
}

RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]


def _loess(values, frac):
    """Local linear LOESS smoother with tricube weights over the integer index."""
    y = np.asarray(values, dtype=float)
    n = y.size
    if n < 3:
        return y.copy()
    x = np.arange(n, dtype=float)
    k = int(min(n, max(3, np.ceil(frac * n))))
    out = np.empty(n)
    for i in range(n):
        dist = np.abs(x - x[i])
        h = np.partition(dist, k - 1)[k - 1]
        if h <= 0:
            w = np.ones(n)
        else:
            u = np.clip(dist / (h * 1.000001), 0.0, 1.0)
            w = (1.0 - u ** 3) ** 3
        sw = w.sum()
        if sw <= 0:
            out[i] = y[i]
            continue
        xm = np.dot(w, x) / sw
        ym = np.dot(w, y) / sw
        sxx = np.dot(w, (x - xm) ** 2)
        if sxx < 1e-12:
            out[i] = ym
        else:
            slope = np.dot(w, (x - xm) * (y - ym)) / sxx
            out[i] = ym + slope * (x[i] - xm)
    return out


def _stl_components(values, period):
    """Simplified STL decomposition. Returns (trend, seasonal, residual) of the last point."""
    y = np.asarray(values, dtype=float)
    n = y.size
    if n == 0:
        return 0.0, 0.0, 0.0
    if period is None or n < 2 * period:
        trend = _loess(y, 0.5)
        seasonal = np.zeros(n)
    else:
        trend = np.zeros(n)
        seasonal = np.zeros(n)
        trend_frac = min(1.0, 1.5 * period / n)
        for _ in range(2):
            detrended = y - trend
            cycle = np.empty(n)
            for k in range(period):
                idx = np.arange(k, n, period)
                cycle[idx] = _loess(detrended[idx], 0.75)
            low = pd.Series(cycle).rolling(period, center=True, min_periods=1).mean().to_numpy()
            low = _loess(low, 0.5)
            seasonal = cycle - low
            trend = _loess(y - seasonal, trend_frac)
    residual = y - trend - seasonal
    return float(trend[-1]), float(seasonal[-1]), float(residual[-1])


class DataProcessor:
    """Runs cleansing, integration, RFM, STL decomposition and segmentation."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        # Configurable industry thresholds: (high_cutoff, mid_cutoff)
        # recency: lower is better; frequency/monetary: higher is better.
        self.recency_thresholds = (30, 90)
        self.frequency_thresholds = (1.0, 0.5)
        self.monetary_thresholds = (5000.0, 1500.0)
        self.relevant_domain_types = list(RELEVANT_DOMAIN_TYPES)
        self.seasonal_period = 12

    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    def data_integration(self):
        """Clean, filter, join and deduplicate the loaded tables."""
        self._require_loaded()

        # Store dimension: fill missing brand, keep high-value relevant stores.
        store = self.store_df.copy()
        brand = store["brand_name"]
        valid_brand = brand.notna() & (brand.astype(str).str.strip() != "")
        store["brand_name"] = brand.where(valid_brand, DEFAULT_BRAND)
        store = store[
            (store["a_value_type"] == HIGH_VALUE_LABEL)
            & (store["private_domain_type"].isin(self.relevant_domain_types))
        ]
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store.drop_duplicates(subset=["store_key"])

        # Sales detail: remove NULL amounts and abnormal records.
        sales = self.sales_df.copy()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date", "store_key", "biz_id"])
        sales = sales[sales["amount"] > 0]

        # Link sales with store dimension via store_key.
        merged = sales.merge(store, on="store_key", how="inner")
        # Remove transactions earlier than store opening date.
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Link with warehouse information via biz_id.
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])[["biz_id", "git_repo"]]
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        merged = merged.sort_values(["store_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        return merged

    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = datetime.now()
        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        span_days = (agg["last_date"] - agg["first_date"]).dt.days
        months = (span_days / 30.0).clip(lower=1.0)
        recency = (now - agg["last_date"]).dt.days.clip(lower=0).astype(int)

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"].to_numpy(),
                "recency": recency.to_numpy(),
                "frequency": (agg["tx_count"] / months).to_numpy(dtype=float),
                "monetary": (agg["total_amount"] / months).to_numpy(dtype=float),
            }
        )
        return result[RFM_COLUMNS]

    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """Per store STL-style decomposition of the monthly average transaction amount.

        Returns the latest trend, seasonal and residual values per store.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].mean()
            full_idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_idx).astype(float).interpolate(limit_direction="both")
            values = series.to_numpy(dtype=float)
            period = self.seasonal_period if values.size >= 2 * self.seasonal_period else None
            trend, seasonal, residual = _stl_components(values, period)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": trend,
                    "seasonal": seasonal,
                    "residual": residual,
                }
            )
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        """value_tag from the ratio of STL trend level to average ticket size per transaction."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "frequency", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan

        frequency = base["frequency"].replace(0, np.nan)
        avg_ticket = base["monetary"] / frequency
        ratio = base["trend"] / avg_ticket

        tags = np.select(
            [ratio >= 1.05, ratio >= 0.95],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        tags = np.where(ratio.isna(), "Stable High Value", tags)

        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        columns = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        df = rfm_df[RFM_COLUMNS].copy().reset_index(drop=True)
        r_high, r_mid = self.recency_thresholds
        f_high, f_mid = self.frequency_thresholds
        m_high, m_mid = self.monetary_thresholds

        rec = df["recency"].to_numpy(dtype=float)
        freq = df["frequency"].to_numpy(dtype=float)
        mon = df["monetary"].to_numpy(dtype=float)

        r_score = np.where(rec <= r_high, 3, np.where(rec <= r_mid, 2, 1)).astype(int)
        f_score = np.where(freq >= f_high, 3, np.where(freq >= f_mid, 2, 1)).astype(int)
        m_score = np.where(mon >= m_high, 3, np.where(mon >= m_mid, 2, 1)).astype(int)

        df["R_score"] = r_score
        df["F_score"] = f_score
        df["M_score"] = m_score
        df["segment"] = [
            SEGMENT_MAP[(int(r), int(f), int(m))] for r, f, m in zip(r_score, f_score, m_score)
        ]
        return df[columns]

    # ------------------------------------------------------------------
    def process_all(self):
        """Whole pipeline; one row per transaction."""
        output_columns = [
            "store_key",
            "store_id",
            "brand_name",
            "org_path",
            "private_domain_type",
            "a_value_type",
            "opening_date",
            "trans_date",
            "biz_id",
            "amount",
            "git_repo",
            "recency",
            "frequency",
            "monetary",
            "segment",
            "value_tag",
            "detail_link",
        ]
        df = self.data_integration()
        if df.empty:
            return pd.DataFrame(columns=output_columns)

        metric_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[["store_id", "recency", "frequency", "monetary", "segment"]]

        result = df.merge(seg, on="store_id", how="left").merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "git://"
            + result["git_repo"].astype(str)
            + "/"
            + result["store_id"].astype(str)
            + "/"
            + date_str
        )
        result = result[output_columns].sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        )
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------
    def segment_statistics(self, processed_df):
        """Store count proportion and amount contribution proportion per segment."""
        columns = ["segment", "store_count", "store_count_proportion", "amount_contribution_proportion"]
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(columns=columns)

        total_stores = processed_df["store_id"].nunique()
        has_amount = "amount" in processed_df.columns
        total_amount = float(processed_df["amount"].sum()) if has_amount else 0.0

        rows = []
        for seg, group in processed_df.groupby("segment"):
            store_count = group["store_id"].nunique()
            store_prop = store_count / total_stores if total_stores else 0.0
            seg_amount = float(group["amount"].sum()) if has_amount else 0.0
            amount_prop = seg_amount / total_amount if total_amount else 0.0
            rows.append(
                {
                    "segment": seg,
                    "store_count": int(store_count),
                    "store_count_proportion": round(store_prop, 4),
                    "amount_contribution_proportion": round(amount_prop, 4),
                }
            )
        return pd.DataFrame(rows, columns=columns)
