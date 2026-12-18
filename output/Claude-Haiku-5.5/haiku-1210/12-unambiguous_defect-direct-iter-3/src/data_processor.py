"""Data integration, cleansing, feature engineering, RFM segmentation and
STL-style time-series decomposition for high-value retail stores."""
import numpy as np
import pandas as pd
from datetime import datetime


class DataProcessor:
    """Runs the analytics pipeline over the loaded simulated tables."""

    TARGET_A_VALUE_TYPE = "High Value"
    RELEVANT_PRIVATE_DOMAIN_TYPES = ["Franchise", "Partner"]
    DEFAULT_BRAND = "Unknown Brand"
    DEFAULT_VALUE_TAG = "Stable High Value"
    DEDUP_KEY = ["biz_id", "trans_date", "store_id"]
    STL_PERIOD = 12
    GROWTH_RATIO = 1.05
    POTENTIAL_RATIO = 0.95

    # Key: (R_high, F_high, M_high), where a dimension is "high" only at score 3.
    SEGMENT_MAP = {
        (1, 1, 1): "High-Value Customer",
        (0, 1, 1): "Important Retention Customer",
        (1, 0, 1): "Important Development Customer",
        (0, 0, 1): "Important Recovery Customer",
        (1, 1, 0): "General Value Customer",
        (0, 1, 0): "General Retained Customer",
        (1, 0, 0): "General New Customer",
        (0, 0, 0): "General Development Customer",
    }

    PROCESSED_COLUMNS = [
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

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None
        # Configurable industry thresholds.
        # recency (days): score 3 if <= high, 2 if <= medium, else 1 (lower is better).
        # frequency / monetary: score 3 if >= high, 2 if >= medium, else 1.
        self.rfm_thresholds = {
            "recency": {"high": 30, "medium": 90},
            "frequency": {"high": 4.0, "medium": 1.5},
            "monetary": {"high": 5000.0, "medium": 1000.0},
        }

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()
        self.processed_df = None

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join store, sales and warehouse tables and keep high-value stores of
        the relevant private domain types."""
        self._check_loaded()
        store = self.store_df.drop_duplicates(subset=["store_key"])
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        merged = self.sales_df.merge(store, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="inner")
        mask = (merged["a_value_type"] == self.TARGET_A_VALUE_TYPE) & merged[
            "private_domain_type"
        ].isin(self.RELEVANT_PRIVATE_DOMAIN_TYPES)
        return merged.loc[mask].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Cleansing
    # ------------------------------------------------------------------ #
    def _cleanse(self, df):
        if df.empty:
            return df.copy()
        data = df.copy()

        # Missing value handling
        data["brand_name"] = data["brand_name"].replace("", np.nan).fillna(self.DEFAULT_BRAND)
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data[data["amount"].notna()]

        # Outlier filtering
        data = data[data["amount"] > 0]
        data = data[data["trans_date"].notna() & (data["trans_date"] >= data["opening_date"])]

        # Deduplication: keep first row after sorting by trans_date descending
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=self.DEDUP_KEY, keep="first")
        return data.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = pd.Timestamp(datetime.now())
        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("trans_date", "size"),
            total_amount=("amount", "sum"),
        )
        span_days = (grouped["last_date"] - grouped["first_date"]).dt.days
        months = np.maximum(span_days.to_numpy(dtype=float) / 30.0, 1.0)
        recency = (now - grouped["last_date"]).dt.days.to_numpy(dtype=float)

        result = pd.DataFrame(
            {
                "store_id": grouped.index.to_numpy(),
                "recency": recency,
                "frequency": grouped["tx_count"].to_numpy(dtype=float) / months,
                "monetary": grouped["total_amount"].to_numpy(dtype=float) / months,
            },
            columns=columns,
        )
        return result.reset_index(drop=True)

    def time_series_decomposition(self, df):
        """Decompose each store's monthly transaction amount series.
        Returns one row per store: store_id, trend, seasonal, residual (latest values)."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        data["month"] = data["trans_date"].dt.to_period("M")
        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = group.groupby("month")["amount"].sum().sort_index()
            full_idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full_idx, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(series, self.STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def _centered_moving_average(self, y, period):
        """Centered moving average (2 x period for even period) with edge padding."""
        kernel = np.ones(period) / period
        if period % 2 == 0:
            kernel = np.r_[0.5, np.ones(period - 1), 0.5] / period
        n = len(y)
        valid = np.convolve(y, kernel, mode="valid")
        half = len(kernel) // 2
        trend = np.empty(n, dtype=float)
        trend[half:half + len(valid)] = valid
        trend[:half] = valid[0]
        trend[half + len(valid):] = valid[-1]
        return trend

    def _estimate_trend(self, y, period):
        n = len(y)
        kernel_len = period + 1 if period % 2 == 0 else period
        if n >= kernel_len:
            return self._centered_moving_average(y, period)
        if n >= 2:
            slope, intercept = np.polyfit(np.arange(n), y, 1)
            return intercept + slope * np.arange(n)
        return y.copy()

    def _stl_decompose(self, y, period=12, inner_iter=2):
        """Lightweight additive STL-style decomposition (trend, seasonal, residual)."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        seasonal = np.zeros(n)
        if n < 2:
            return y.copy(), seasonal, y - y
        trend = self._estimate_trend(y, period)
        for _ in range(inner_iter):
            if n >= 2 * period:
                detrended = y - trend
                pattern = np.array(
                    [detrended[p::period].mean() for p in range(period)], dtype=float
                )
                pattern -= pattern.mean()
                seasonal = pattern[np.arange(n) % period]
            trend = self._estimate_trend(y - seasonal, period)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store with value_tag derived from RFM monetary and STL trend."""
        base = rfm_df[["store_id", "monetary"]].copy()
        merged = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        trend = merged["trend"].fillna(merged["monetary"]).astype(float)
        monetary = merged["monetary"].astype(float).replace(0, np.nan)
        ratio = (trend / monetary).to_numpy(dtype=float)
        tags = np.select(
            [ratio >= self.GROWTH_RATIO, ratio <= self.POTENTIAL_RATIO],
            ["Growth High Value", "Potential High Value"],
            default=self.DEFAULT_VALUE_TAG,
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        th = self.rfm_thresholds
        r = out["recency"].to_numpy(dtype=float)
        f = out["frequency"].to_numpy(dtype=float)
        m = out["monetary"].to_numpy(dtype=float)

        r_score = np.select(
            [r <= th["recency"]["high"], r <= th["recency"]["medium"]],
            [3, 2],
            default=1,
        )
        f_score = np.select(
            [f >= th["frequency"]["high"], f >= th["frequency"]["medium"]],
            [3, 2],
            default=1,
        )
        m_score = np.select(
            [m >= th["monetary"]["high"], m >= th["monetary"]["medium"]],
            [3, 2],
            default=1,
        )

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = [
            self.SEGMENT_MAP[(int(rs == 3), int(fs == 3), int(ms == 3))]
            for rs, fs, ms in zip(r_score, f_score, m_score)
        ]
        return out

    def segment_statistics(self, processed_df):
        """Store count and amount contribution proportions per segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if processed_df is None or processed_df.empty:
            return pd.DataFrame(columns=columns)
        total_stores = processed_df["store_id"].nunique()
        total_amount = float(processed_df["amount"].sum())
        stats = (
            processed_df.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_total=("amount", "sum"))
            .reset_index()
        )
        stats["store_ratio"] = stats["store_count"] / total_stores
        stats["amount_ratio"] = (
            stats["amount_total"] / total_amount if total_amount > 0 else 0.0
        )
        return stats[columns]

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        self._check_loaded()
        integrated = self.data_integration()
        cleaned = self._cleanse(integrated)
        if cleaned.empty:
            self.processed_df = pd.DataFrame(columns=self.PROCESSED_COLUMNS)
            return self.processed_df.copy()

        metric_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        rfm_seg = self.rfm_segmentation(rfm)
        decomp = self.time_series_decomposition(metric_input)
        tags = self.generate_value_tags(rfm_seg, decomp)

        rfm_cols = rfm_seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = cleaned.merge(rfm_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["value_tag"] = result["value_tag"].fillna(self.DEFAULT_VALUE_TAG)

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/stores/"
            + result["store_id"].astype(str)
            + "/transactions/"
            + date_str
        )

        result = result.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        result = result[self.PROCESSED_COLUMNS + [
            c for c in result.columns if c not in self.PROCESSED_COLUMNS
        ]]
        self.processed_df = result
        return result.copy()
