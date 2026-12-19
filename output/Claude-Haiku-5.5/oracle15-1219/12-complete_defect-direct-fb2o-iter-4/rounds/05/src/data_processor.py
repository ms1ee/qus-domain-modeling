"""Data integration, cleansing, feature engineering, RFM segmentation and STL decomposition."""

from datetime import datetime

import numpy as np
import pandas as pd


SEGMENT_MAP = {
    # (R high, F high, M high) -> segment name
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}
SEGMENT_NAMES = list(SEGMENT_MAP.values())

PROCESSED_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_key",
    "amount",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "a_value_type",
    "opening_date",
    "git_repo",
    "recency",
    "frequency",
    "monetary",
    "segment",
    "value_tag",
    "detail_link",
]

STORE_EXPECTED_COLUMNS = {
    "store_key": None,
    "store_id": None,
    "brand_name": "Unknown Brand",
    "org_path": None,
    "private_domain_type": None,
    "a_value_type": None,
    "opening_date": None,
}
SALES_EXPECTED_COLUMNS = {
    "trans_date": None,
    "store_key": None,
    "amount": None,
    "biz_id": None,
}
WAREHOUSE_EXPECTED_COLUMNS = {
    "biz_id": None,
    "git_repo": None,
}


class DataProcessor:
    """Runs the analytics pipeline over the loaded simulated tables."""

    # Configurable tier cut points (fractions of the rank distribution).
    # Bottom third -> score 1, middle third -> score 2, top third -> score 3.
    # For recency, lower values are better, so the ranking is inverted.
    RFM_TIER_CUTS = (1.0 / 3.0, 2.0 / 3.0)
    DETAIL_LINK_BASE = "http://localhost:8080/store-detail"
    HIGH_VALUE_TYPE = "high value"
    STL_PERIOD = 12

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    @staticmethod
    def _ensure_columns(df, expected):
        out = df.copy()
        for col, default in expected.items():
            if col not in out.columns:
                out[col] = default
        return out

    def load_data(self, store_df, sales_df, warehouse_df):
        store = self._ensure_columns(store_df, STORE_EXPECTED_COLUMNS)
        sales = self._ensure_columns(sales_df, SALES_EXPECTED_COLUMNS)
        wh = self._ensure_columns(warehouse_df, WAREHOUSE_EXPECTED_COLUMNS)

        self.store_df = store.copy()
        self.sales_df = sales.copy()
        self.warehouse_df = wh.copy()

        self.store_df["opening_date"] = pd.to_datetime(
            self.store_df["opening_date"], errors="coerce"
        )
        self.store_df["a_value_type"] = self.store_df["a_value_type"].astype(str).str.strip()
        self.sales_df["trans_date"] = pd.to_datetime(
            self.sales_df["trans_date"], errors="coerce"
        )
        self.sales_df["amount"] = pd.to_numeric(self.sales_df["amount"], errors="coerce")

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Left-join sales to stores on store_key, then left-join warehouse on biz_id."""
        self._check_loaded()

        # Avoid suffixed duplicate columns: the store table's values take precedence
        # for any non-key column that also appears in the sales table.
        sales = self.sales_df.drop(
            columns=[c for c in self.sales_df.columns
                     if c in self.store_df.columns and c != "store_key"],
            errors="ignore",
        )
        df = sales.merge(self.store_df, on="store_key", how="left")

        wh = self.warehouse_df.drop(
            columns=[c for c in self.warehouse_df.columns
                     if c in df.columns and c != "biz_id"],
            errors="ignore",
        )
        df = df.merge(wh, on="biz_id", how="left")
        return df.reset_index(drop=True)

    def _filter_high_value(self, df):
        """Conditional filter: retain only stores with a_value_type='High Value'."""
        if df is None or df.empty:
            return df.copy() if df is not None else df
        normalized = df["a_value_type"].astype(str).str.strip().str.lower()
        return df[normalized == self.HIGH_VALUE_TYPE].copy()

    # ------------------------------------------------------------------ #
    # Cleansing
    # ------------------------------------------------------------------ #
    def _cleanse(self, df):
        if df.empty:
            return df.copy()
        df = df.copy()

        # Missing brand -> default
        brand = df["brand_name"]
        empty_brand = brand.isna() | brand.astype(str).str.strip().eq("")
        df.loc[empty_brand, "brand_name"] = "Unknown Brand"

        # Missing amount / date
        df = df[df["amount"].notna()]
        df = df[df["trans_date"].notna()]

        # Outliers: non-positive amount, or transaction before store opening
        df = df[pd.to_numeric(df["amount"], errors="coerce") > 0]
        before_open = df["opening_date"].notna() & (df["trans_date"] < df["opening_date"])
        df = df[~before_open]

        # Deduplication on biz_id + trans_date + store_id, keep latest (desc sort first row)
        df = df.sort_values("trans_date", ascending=False, kind="mergesort")
        df = df.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        return df.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(
            drop=True
        )

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        now = pd.Timestamp(datetime.now())
        g = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("trans_date", "count"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        months = ((g["last_date"] - g["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (now - g["last_date"]).dt.days.clip(lower=0)

        return pd.DataFrame(
            {
                "store_id": g["store_id"].values,
                "recency": recency.astype(float).values,
                "frequency": (g["txn_count"] / months).astype(float).values,
                "monetary": (g["total_amount"] / months).astype(float).values,
            }
        )

    # ------------------------------------------------------------------ #
    # STL-style time series decomposition
    # ------------------------------------------------------------------ #
    @staticmethod
    def _odd_window(w, n):
        if n < 3:
            return max(1, n)
        w = min(int(w), n)
        if w % 2 == 0:
            w -= 1
        return max(3, w)

    @staticmethod
    def _loess(y, window):
        """Local linear LOESS smoothing with tricube weights."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            return np.array([], dtype=float)
        half = max(1, window // 2)
        x = np.arange(n, dtype=float)
        out = np.empty(n, dtype=float)
        for i in range(n):
            lo = max(0, i - half)
            hi = min(n, i + half + 1)
            xs = x[lo:hi]
            ys = y[lo:hi]
            dist = np.abs(xs - i)
            maxd = dist.max() + 1.0
            w = np.clip((1.0 - (dist / maxd) ** 3) ** 3, 0.0, None)
            sw = w.sum()
            if sw <= 0:
                out[i] = ys.mean()
                continue
            mx = (w * xs).sum() / sw
            my = (w * ys).sum() / sw
            sxx = (w * (xs - mx) ** 2).sum()
            if sxx < 1e-12:
                out[i] = my
            else:
                b = (w * (xs - mx) * (ys - my)).sum() / sxx
                out[i] = my + b * (i - mx)
        return out

    def _stl_decompose(self, y, period=None, n_inner=2):
        """Simplified STL: iterative loess trend + cycle-subseries seasonal smoothing."""
        period = period or self.STL_PERIOD
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n < 4:
            trend = np.full(n, y.mean() if n else 0.0)
            seasonal = np.zeros(n)
            return trend, seasonal, y - trend - seasonal

        p = period if n >= 2 * period else max(2, n // 2)
        trend_win = self._odd_window(int(np.ceil(1.5 * p)) + 1, n)

        seasonal = np.zeros(n)
        trend = np.zeros(n)
        for _ in range(n_inner):
            trend = self._loess(y - seasonal, trend_win)
            detrended = y - trend
            new_seasonal = np.zeros(n)
            for k in range(p):
                sub = detrended[k::p]
                if len(sub) == 0:
                    continue
                if len(sub) >= 3:
                    w = self._odd_window(7, len(sub))
                    new_seasonal[k::p] = self._loess(sub, w)
                else:
                    new_seasonal[k::p] = sub.mean()
            seasonal = new_seasonal - new_seasonal.mean()

        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")

        rows = []
        for store_id, grp in d.groupby("store_id"):
            monthly = grp.groupby(grp["trans_date"].dt.to_period("M"))["amount"].sum()
            full = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            series = monthly.reindex(full, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, resid = self._stl_decompose(series, self.STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    # net change of the trend component across the observed period
                    "trend": float(trend[-1] - trend[0]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(resid[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        if decomp_df is not None and not decomp_df.empty:
            decomp_part = decomp_df[["store_id", "trend"]]
        else:
            decomp_part = pd.DataFrame({"store_id": [], "trend": []})

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_part, on="store_id", how="left"
        )
        merged["trend"] = merged["trend"].fillna(0.0)
        median_monetary = merged["monetary"].median()

        conditions = [
            merged["trend"] > 0,
            merged["monetary"] >= median_monetary,
        ]
        choices = ["Growth High Value", "Stable High Value"]
        merged["value_tag"] = np.select(conditions, choices, default="Potential High Value")
        return merged[columns].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def _score(self, values, higher_is_better):
        """Tier 1-3 by rank within the data (3 = best tier)."""
        v = pd.to_numeric(pd.Series(values), errors="coerce").reset_index(drop=True)
        if not higher_is_better:
            v = -v
        pct = v.rank(method="average", pct=True).to_numpy(dtype=float)
        low_cut, high_cut = self.RFM_TIER_CUTS
        score = np.where(pct > high_cut, 3, np.where(pct > low_cut, 2, 1))
        return score.astype(int)

    def rfm_segmentation(self, rfm_df):
        out = rfm_df.copy().reset_index(drop=True)
        out["R_score"] = self._score(out["recency"], higher_is_better=False)
        out["F_score"] = self._score(out["frequency"], higher_is_better=True)
        out["M_score"] = self._score(out["monetary"], higher_is_better=True)

        keys = zip(
            (out["R_score"] == 3).tolist(),
            (out["F_score"] == 3).tolist(),
            (out["M_score"] == 3).tolist(),
        )
        out["segment"] = [SEGMENT_MAP[k] for k in keys]
        return out

    def segment_statistics(self, processed_df):
        """Store count and transaction amount proportions per segment type."""
        if processed_df is None or processed_df.empty:
            counts = pd.Series(0, index=SEGMENT_NAMES, dtype=float)
            amounts = pd.Series(0.0, index=SEGMENT_NAMES, dtype=float)
        else:
            stores = processed_df[["store_id", "segment"]].drop_duplicates()
            counts = stores.groupby("segment").size().reindex(SEGMENT_NAMES, fill_value=0)
            amounts = (
                processed_df.groupby("segment")["amount"]
                .sum()
                .reindex(SEGMENT_NAMES, fill_value=0.0)
            )
        total_stores = float(counts.sum())
        total_amount = float(amounts.sum())
        store_ratio = counts / total_stores if total_stores > 0 else counts * 0.0
        amount_ratio = amounts / total_amount if total_amount > 0 else amounts * 0.0
        return pd.DataFrame(
            {
                "segment": SEGMENT_NAMES,
                "store_count": counts.values,
                "store_ratio": store_ratio.values,
                "amount_sum": amounts.values,
                "amount_ratio": amount_ratio.values,
            }
        )

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        joined = self.data_integration()
        high_value = self._filter_high_value(joined)
        cleaned = self._cleanse(high_value)

        if cleaned.empty:
            return pd.DataFrame(columns=PROCESSED_COLUMNS)

        rfm_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = cleaned.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            self.DETAIL_LINK_BASE
            + "?store_key="
            + result["store_key"].astype(str)
            + "&store_id="
            + result["store_id"].astype(str)
            + "&biz_id="
            + result["biz_id"].astype(str)
            + "&trans_date="
            + dates
        )

        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort")
        result = result.reset_index(drop=True)
        for col in PROCESSED_COLUMNS:
            if col not in result.columns:
                result[col] = np.nan
        return result[PROCESSED_COLUMNS]
