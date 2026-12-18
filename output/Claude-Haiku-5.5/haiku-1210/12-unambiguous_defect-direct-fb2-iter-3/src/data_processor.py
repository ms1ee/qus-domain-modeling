"""Data cleansing, integration, feature engineering, RFM segmentation and
STL-based time-series decomposition for high-value store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd


RELEVANT_PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat"]
HIGH_VALUE_LABEL = "High Value"
DEFAULT_BRAND = "Unknown Brand"
STL_PERIOD = 12

# (R high, F high, M high) -> segment name. "High" means score 3 only.
SEGMENT_MAP = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}
SEGMENT_NAMES = list(dict.fromkeys(SEGMENT_MAP.values()))

PROCESSED_EXTRA_COLUMNS = [
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]


class DataProcessor:
    """Runs the full cleansing / feature-engineering pipeline."""

    # Configurable industry thresholds.
    # recency: days since last transaction (lower is better)
    # frequency: average transactions per month (higher is better)
    # monetary: average monthly transaction amount (higher is better)
    RFM_THRESHOLDS = {
        "recency": {"high": 30, "medium": 90},
        "frequency": {"high": 1.0, "medium": 0.5},
        "monetary": {"high": 1000.0, "medium": 400.0},
    }

    # Value-tag thresholds on trend / monetary ratio.
    GROWTH_RATIO = 1.05
    STABLE_RATIO = 0.95

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self.relevant_domain_types = list(RELEVANT_PRIVATE_DOMAIN_TYPES)

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        if store_df is None or sales_df is None or warehouse_df is None:
            raise ValueError("store_df, sales_df and warehouse_df must all be provided")
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Multi-table integration and filtering
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join the loaded tables and keep only high-value stores with relevant
        private domain types. All columns of the joined tables are retained.

        Cleansing (NULL removal, outliers, deduplication) is applied in
        process_all().
        """
        self._check_loaded()
        store = self._prepare_store(self._store_df)
        sales = self._prepare_sales(self._sales_df)
        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")

        # Store dimension and warehouse tables are authoritative for their own
        # attributes; drop overlapping non-key columns from the incoming table
        # so merges never produce _x/_y suffixed columns.
        sales = self._drop_overlap(sales, store, keys={"store_key"})
        joined = sales.merge(store, on="store_key", how="inner")

        joined = self._drop_overlap(joined, warehouse, keys={"biz_id"})
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        mask = (joined["a_value_type"] == HIGH_VALUE_LABEL) & joined[
            "private_domain_type"
        ].isin(self.relevant_domain_types)
        return joined.loc[mask].reset_index(drop=True)

    @staticmethod
    def _drop_overlap(left, right, keys):
        """Remove columns from `left` that also exist in `right` (except keys)."""
        right_cols = set(right.columns)
        overlap = [c for c in left.columns if c in right_cols and c not in keys]
        if not overlap:
            return left
        return left.drop(columns=overlap)

    def _prepare_store(self, store_df):
        df = store_df.copy()
        if "brand_name" not in df.columns:
            df["brand_name"] = DEFAULT_BRAND
        brand = df["brand_name"]
        blank = brand.isna() | (brand.astype(str).str.strip() == "")
        df["brand_name"] = brand.where(~blank, DEFAULT_BRAND)
        if "opening_date" in df.columns:
            df["opening_date"] = pd.to_datetime(df["opening_date"], errors="coerce")
        return df

    def _prepare_sales(self, sales_df):
        df = sales_df.copy()
        df["trans_date"] = pd.to_datetime(df["trans_date"], errors="coerce")
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        return df

    # ------------------------------------------------------------------ #
    # Cleansing and deduplication
    # ------------------------------------------------------------------ #
    def _cleanse(self, df):
        """Remove NULL amounts, abnormal transactions and duplicates."""
        if df.empty:
            return df
        out = df.dropna(subset=["amount", "trans_date"])
        mask = out["amount"] > 0
        if "opening_date" in out.columns:
            mask = mask & (out["trans_date"] >= out["opening_date"])
        out = out.loc[mask]
        return self._deduplicate(out)

    def _deduplicate(self, df):
        if df.empty:
            return df
        ordered = df.sort_values("trans_date", ascending=False, kind="mergesort")
        deduped = ordered.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        return deduped.sort_index()

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        out_cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=out_cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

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

        months = (grp["last_date"] - grp["first_date"]).dt.days / 30.0
        months = np.maximum(months.to_numpy(dtype=float), 1.0)

        now = pd.Timestamp(datetime.now())
        recency = (now - grp["last_date"]).dt.days.to_numpy()

        return pd.DataFrame(
            {
                "store_id": grp["store_id"].to_numpy(),
                "recency": recency.astype(int),
                "frequency": grp["txn_count"].to_numpy(dtype=float) / months,
                "monetary": grp["total_amount"].to_numpy(dtype=float) / months,
            },
            columns=out_cols,
        )

    # ------------------------------------------------------------------ #
    # STL time-series decomposition (self-contained implementation)
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """Return one row per store: store_id, trend, seasonal, residual.

        Monthly total transaction amounts per store are decomposed with STL;
        the latest-month component values are reported.
        """
        out_cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=out_cols)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d["month"] = d["trans_date"].dt.to_period("M")

        monthly = d.groupby(["store_id", "month"])["amount"].sum()

        rows = []
        for store_id, series in monthly.groupby(level=0):
            s = series.droplevel(0)
            idx = pd.period_range(s.index.min(), s.index.max(), freq="M")
            s = s.reindex(idx, fill_value=0.0)
            y = s.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl(y, period=STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=out_cols)

    @classmethod
    def _stl(cls, y, period=STL_PERIOD, inner_iter=2):
        """Simplified STL: returns (trend, seasonal, residual) arrays."""
        y = np.asarray(y, dtype=float)
        n = y.size
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty
        if n < 3:
            trend = np.full(n, y.mean())
            return trend, np.zeros(n), y - trend

        x = np.arange(n, dtype=float)
        trend_span = int(min(n, max(3, int(1.5 * period) | 1)))
        use_seasonal = n >= 2 * period

        seasonal = np.zeros(n)
        trend = np.zeros(n)
        for _ in range(inner_iter):
            trend = cls._loess(x, y - seasonal, x, trend_span)
            if use_seasonal:
                seasonal = cls._seasonal_component(y - trend, period, trend_span)

        residual = y - trend - seasonal
        return trend, seasonal, residual

    @classmethod
    def _seasonal_component(cls, detrended, period, low_span):
        n = detrended.size
        x = np.arange(n, dtype=float)
        cycle = np.zeros(n)
        for k in range(period):
            idx = np.arange(k, n, period)
            if idx.size == 0:
                continue
            sub_x = np.arange(idx.size, dtype=float)
            cycle[idx] = cls._loess(sub_x, detrended[idx], sub_x, min(idx.size, 7))

        low = cls._moving_average(cycle, period)
        low = cls._moving_average(low, period)
        low = cls._moving_average(low, 3)
        low = cls._loess(x, low, x, low_span)
        return cycle - low

    @staticmethod
    def _moving_average(values, window):
        return (
            pd.Series(values)
            .rolling(window=window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )

    @staticmethod
    def _loess(x, y, x_eval, span):
        """Locally weighted linear regression (tricube weights)."""
        x = np.asarray(x, dtype=float)
        y = np.asarray(y, dtype=float)
        n = x.size
        k = int(max(1, min(span, n)))
        x_eval = np.asarray(x_eval, dtype=float)
        out = np.empty(x_eval.size, dtype=float)

        for i, xe in enumerate(x_eval):
            dist = np.abs(x - xe)
            idx = np.argsort(dist, kind="stable")[:k]
            d = dist[idx]
            xs = x[idx]
            ys = y[idx]
            h = d.max() * 1.0001
            if h <= 0:
                w = np.ones(k)
            else:
                w = (1.0 - (d / h) ** 3) ** 3
            sw = w.sum()
            if sw <= 0:
                out[i] = ys.mean()
                continue
            xm = np.dot(w, xs) / sw
            ym = np.dot(w, ys) / sw
            var = np.dot(w, (xs - xm) ** 2)
            if var <= 1e-12:
                out[i] = ym
            else:
                slope = np.dot(w, (xs - xm) * (ys - ym)) / var
                out[i] = ym + slope * (xe - xm)
        return out

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store: store_id, value_tag."""
        out_cols = ["store_id", "value_tag"]
        if rfm_df is None or decomp_df is None or rfm_df.empty or decomp_df.empty:
            return pd.DataFrame(columns=out_cols)

        merged = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=out_cols)

        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        ratio = np.zeros(len(merged), dtype=float)
        positive = monetary > 0
        ratio[positive] = trend[positive] / monetary[positive]

        active = merged["recency"].to_numpy() <= self.RFM_THRESHOLDS["recency"]["medium"]
        tags = np.select(
            [
                (ratio >= self.GROWTH_RATIO) & active,
                ratio >= self.STABLE_RATIO,
            ],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame(
            {"store_id": merged["store_id"].to_numpy(), "value_tag": tags},
            columns=out_cols,
        )

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        t = self.RFM_THRESHOLDS
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        rec = out["recency"].to_numpy(dtype=float)
        freq = out["frequency"].to_numpy(dtype=float)
        mon = out["monetary"].to_numpy(dtype=float)

        out["R_score"] = np.select(
            [rec <= t["recency"]["high"], rec <= t["recency"]["medium"]],
            [3, 2],
            default=1,
        )
        out["F_score"] = np.select(
            [freq >= t["frequency"]["high"], freq >= t["frequency"]["medium"]],
            [3, 2],
            default=1,
        )
        out["M_score"] = np.select(
            [mon >= t["monetary"]["high"], mon >= t["monetary"]["medium"]],
            [3, 2],
            default=1,
        )

        out["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(out["R_score"], out["F_score"], out["M_score"])
        ]
        return out

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; one row per transaction."""
        joined = self.data_integration()
        df = self._cleanse(joined)
        base_cols = list(df.columns)
        empty_result_cols = base_cols + PROCESSED_EXTRA_COLUMNS

        if df.empty:
            return pd.DataFrame(columns=empty_result_cols)

        base = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_info = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )

        result = df.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        repo = result["git_repo"].fillna("").astype(str)
        store_key = result["store_key"].astype(str)
        result["detail_link"] = (
            "repo://"
            + repo
            + "/stores/"
            + result["store_id"].astype(str)
            + "?store_key="
            + store_key
            + "&trans_date="
            + date_str
        )
        return result.reset_index(drop=True)
