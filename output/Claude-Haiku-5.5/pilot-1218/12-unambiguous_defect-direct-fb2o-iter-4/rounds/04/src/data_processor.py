"""Data integration, cleansing, feature engineering, RFM segmentation and STL decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd


TARGET_A_VALUE_TYPE = "High Value"
# None means no private-domain-type restriction beyond the high-value condition.
# Provide a list to restrict stores to specific relevant private domain types.
RELEVANT_PRIVATE_DOMAIN_TYPES = None
DEFAULT_BRAND_NAME = "Unknown Brand"

# Thresholds per RFM dimension as (high_cut, low_cut).
# None means data-driven tertile cut points are used.
DEFAULT_RFM_THRESHOLDS = {
    "recency": None,      # days since last transaction; lower is better
    "frequency": None,    # average monthly transactions; higher is better
    "monetary": None,     # average monthly transaction amount; higher is better
}
TREND_THRESHOLD = 0.05    # relative STL trend threshold for growth / decline
STL_PERIOD = 12
STL_SEASONAL_WINDOW = 7
STL_INNER_ITERATIONS = 2

# Keys are (R_high, F_high, M_high); a dimension is "high" only at score 3.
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

INTEGRATED_COLUMNS = [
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
RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
DECOMP_COLUMNS = ["store_id", "trend", "seasonal", "residual"]
TAG_COLUMNS = ["store_id", "value_tag"]
PROCESSED_COLUMNS = INTEGRATED_COLUMNS + [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


def _odd_at_least(value):
    v = int(max(1, np.ceil(value)))
    return v if v % 2 == 1 else v + 1


def _loess(x, y, window, x_eval=None):
    """Tricube-weighted local linear regression (LOESS) evaluated at x_eval."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x_eval is None:
        x_eval = x
    n = len(x)
    k = max(1, min(int(window), n))
    out = np.empty(len(x_eval), dtype=float)
    for i, x0 in enumerate(x_eval):
        d = np.abs(x - x0)
        idx = np.argsort(d, kind="mergesort")[:k]
        dmax = d[idx].max()
        if dmax <= 0:
            w = np.ones(k)
        else:
            w = (1.0 - (d[idx] / dmax) ** 3) ** 3
        w = np.clip(w, 0.0, None)
        xs = x[idx]
        ys = y[idx]
        sw = w.sum()
        if sw <= 0:
            out[i] = ys.mean()
            continue
        if k < 2:
            out[i] = np.sum(w * ys) / sw
            continue
        xm = np.sum(w * xs) / sw
        ym = np.sum(w * ys) / sw
        var = np.sum(w * (xs - xm) ** 2)
        if var <= 1e-12:
            out[i] = ym
            continue
        slope = np.sum(w * (xs - xm) * (ys - ym)) / var
        out[i] = ym + slope * (x0 - xm)
    return out


class DataProcessor:
    """Loads simulated tables, cleanses them and produces the analytics dataset."""

    def __init__(
        self,
        relevant_domain_types=None,
        rfm_thresholds=None,
        trend_threshold=TREND_THRESHOLD,
        stl_period=STL_PERIOD,
    ):
        if relevant_domain_types is None:
            relevant_domain_types = RELEVANT_PRIVATE_DOMAIN_TYPES
        self.relevant_domain_types = (
            None if relevant_domain_types is None else list(relevant_domain_types)
        )
        self.rfm_thresholds = dict(DEFAULT_RFM_THRESHOLDS)
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)
        self.trend_threshold = float(trend_threshold)
        self.stl_period = int(stl_period)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        if store_df is None or sales_df is None or warehouse_df is None:
            raise ValueError("store_df, sales_df and warehouse_df must all be provided")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    # ---------------------------------------------------------- integration
    def _clean_stores(self, store_df):
        df = store_df.copy()

        # Optional / descriptive columns: create defaults when absent.
        if "brand_name" not in df.columns:
            df["brand_name" ] = None
        df["brand_name"] = df["brand_name"].astype(object)
        mask = df["brand_name"].isna() | (df["brand_name"].astype(str).str.strip() == "")
        df.loc[mask, "brand_name"] = DEFAULT_BRAND_NAME
        for col in ["org_path", "private_domain_type", "a_value_type"]:
            if col not in df.columns:
                df[col] = None

        if "opening_date" not in df.columns:
            df["opening_date"] = pd.NaT
        df["opening_date"] = pd.to_datetime(df["opening_date"], errors="coerce")

        # High-value condition (applied only when the attribute exists).
        keep = pd.Series(True, index=df.index)
        if "a_value_type" in df.columns:
            keep &= df["a_value_type"] == TARGET_A_VALUE_TYPE
        if self.relevant_domain_types is not None:
            keep &= df["private_domain_type"].isin(self.relevant_domain_types)
        return df[keep].copy()

    def _clean_sales(self, sales_df):
        df = sales_df.copy()
        df["trans_date"] = pd.to_datetime(df["trans_date"], errors="coerce")
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        df = df.dropna(subset=["amount", "trans_date", "store_key", "biz_id"])
        df = df[df["amount"] > 0]
        return df.copy()

    def _clean_warehouse(self, warehouse_df):
        df = warehouse_df.copy()
        if "git_repo" not in df.columns:
            df["git_repo"] = None
        return df.drop_duplicates(subset=["biz_id"], keep="first")

    @staticmethod
    def _deduplicate(df):
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        return df.sort_index()

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data first.")

        stores = self._clean_stores(self.store_df)
        sales = self._clean_sales(self.sales_df)
        warehouses = self._clean_warehouse(self.warehouse_df)

        joined = sales.merge(stores, on="store_key", how="inner")
        # Remove transactions earlier than the store opening date (when known).
        before_open = joined["trans_date"] < joined["opening_date"]
        joined = joined[~before_open.fillna(False)]
        joined = joined.merge(warehouses, on="biz_id", how="inner")
        joined = self._deduplicate(joined)

        if joined.empty:
            return pd.DataFrame(columns=INTEGRATED_COLUMNS)
        return joined[INTEGRATED_COLUMNS].reset_index(drop=True)

    @staticmethod
    def _prepare_sales(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["store_id", "trans_date", "amount"])

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency (days), frequency and monetary (monthly averages)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = data.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(float)
        agg["months"] = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["txn_count"] / agg["months"]
        agg["monetary"] = agg["total_amount"] / agg["months"]
        return agg[RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------ STL decomposition
    def _stl_components(self, y):
        """Simplified STL (seasonal-trend decomposition by LOESS) on a 1-D series."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n < 4:
            level = float(np.mean(y)) if n else 0.0
            trend = np.full(n, level)
            return trend, np.zeros(n), y - trend

        period = max(2, min(self.stl_period, n // 2))
        seasonal_window = STL_SEASONAL_WINDOW
        trend_window = _odd_at_least(1.5 * period / (1.0 - 1.5 / seasonal_window))
        low_window = _odd_at_least(period)

        x = np.arange(n, dtype=float)
        trend = np.zeros(n)
        seasonal = np.zeros(n)
        for _ in range(STL_INNER_ITERATIONS):
            detrended = y - trend
            cycle = np.zeros(n)
            for phase in range(period):
                idx = np.arange(phase, n, period)
                sub_x = np.arange(len(idx), dtype=float)
                cycle[idx] = _loess(sub_x, detrended[idx], min(seasonal_window, len(idx)))
            low = _loess(x, cycle, low_window)
            seasonal = cycle - low
            trend = _loess(x, y - seasonal, trend_window)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """One row per store with scale-free trend, seasonal and residual features."""
        if df is None or df.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)
        data = self._prepare_sales(df)
        if data.empty:
            return pd.DataFrame(columns=DECOMP_COLUMNS)

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = grp.groupby(grp["trans_date"].dt.to_period("M"))["amount"].sum()
            months = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(months, fill_value=0.0).to_numpy(dtype=float)
            if len(series) < 2:
                rows.append((store_id, 0.0, 0.0, 0.0))
                continue
            level = max(float(series.mean()), 1e-9)
            trend, seasonal, residual = self._stl_components(series)
            trend_val = (trend[-1] - trend[0]) / level      # relative trend change
            seasonal_val = float(np.ptp(seasonal)) / level  # relative seasonal amplitude
            residual_val = float(np.std(residual)) / level  # relative residual volatility
            rows.append((store_id, float(trend_val), float(seasonal_val), float(residual_val)))
        return pd.DataFrame(rows, columns=DECOMP_COLUMNS)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store with value_tag combining RFM frequency and STL trend."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=TAG_COLUMNS)

        merged = rfm_df[["store_id", "frequency"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            merged = merged.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            merged["trend"] = np.nan
        merged["trend"] = merged["trend"].fillna(0.0)

        freq_median = merged["frequency"].median()
        t = self.trend_threshold
        conditions = [
            merged["trend"] > t,
            merged["trend"] < -t,
            (merged["trend"].abs() <= t) & (merged["frequency"] < freq_median),
        ]
        choices = ["Growth High Value", "Potential High Value", "Potential High Value"]
        merged["value_tag"] = np.select(conditions, choices, default="Stable High Value")
        return merged[TAG_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------ RFM segmentation
    def _score(self, series, key, higher_is_better):
        values = series.astype(float).to_numpy()
        thresholds = self.rfm_thresholds.get(key)
        if thresholds is None:
            if higher_is_better:
                high_cut = np.quantile(values, 2.0 / 3.0)
                low_cut = np.quantile(values, 1.0 / 3.0)
            else:
                high_cut = np.quantile(values, 1.0 / 3.0)
                low_cut = np.quantile(values, 2.0 / 3.0)
        else:
            high_cut, low_cut = thresholds

        if higher_is_better:
            scores = np.where(values >= high_cut, 3, np.where(values >= low_cut, 2, 1))
        else:
            scores = np.where(values <= high_cut, 3, np.where(values <= low_cut, 2, 1))
        return pd.Series(scores, index=series.index, dtype=int)

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        df = rfm_df.copy()
        if df.empty:
            for col in ["R_score", "F_score", "M_score"]:
                df[col] = pd.Series(dtype=int)
            df["segment"] = pd.Series(dtype=object)
            return df

        df["R_score"] = self._score(df["recency"], "recency", higher_is_better=False)
        df["F_score"] = self._score(df["frequency"], "frequency", higher_is_better=True)
        df["M_score"] = self._score(df["monetary"], "monetary", higher_is_better=True)
        df["segment"] = [
            SEGMENT_NAMES[(r == 3, f == 3, m == 3)]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        return df.reset_index(drop=True)

    # --------------------------------------------------------- full pipeline
    @staticmethod
    def build_detail_link(git_repo, store_key, store_id, trans_date):
        """Copyable https URI: host = warehouse repo, path = store and transaction date,
        query = store key and transaction date."""
        date_text = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
        return (
            f"https://{git_repo}/stores/{store_id}/transactions/{date_text}"
            f"?store_key={store_key}&trans_date={date_text}"
        )

    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        df = self.data_integration()
        if df.empty:
            self.processed_df = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self.processed_df

        metric_input = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[["store_id", "recency", "frequency", "monetary", "segment"]]

        result = df.merge(seg, on="store_id", how="left").merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self.build_detail_link(g, k, s, d)
            for g, k, s, d in zip(
                result["git_repo"],
                result["store_key"],
                result["store_id"],
                result["trans_date"],
            )
        ]
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.processed_df = result[PROCESSED_COLUMNS]
        return self.processed_df

    # ------------------------------------------------------ statistics/filters
    @staticmethod
    def segment_statistics(df):
        """Store count and amount contribution proportions per segment."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        store_counts = df.groupby("segment")["store_id"].nunique()
        amount_totals = df.groupby("segment")["amount"].sum()
        out = pd.DataFrame(
            {"store_count": store_counts, "amount_total": amount_totals}
        ).reset_index()
        out["store_ratio"] = out["store_count"] / total_stores if total_stores else 0.0
        out["amount_ratio"] = out["amount_total"] / total_amount if total_amount else 0.0
        return out[columns].sort_values("amount_total", ascending=False).reset_index(drop=True)

    @staticmethod
    def filter_by_segment(df, segment):
        if segment is None:
            return df.copy()
        mask = df["segment"].astype(str).str.lower() == str(segment).strip().lower()
        return df[mask].copy()

    @staticmethod
    def filter_by_date_range(df, start=None, end=None):
        dates = pd.to_datetime(df["trans_date"])
        mask = pd.Series(True, index=df.index)
        if start is not None:
            mask &= dates >= pd.Timestamp(start)
        if end is not None:
            mask &= dates < pd.Timestamp(end) + pd.Timedelta(days=1)
        return df[mask].copy()
