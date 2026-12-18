"""Data integration, cleansing, RFM metrics, STL decomposition and segmentation."""

import math
from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the full analytics pipeline on loaded store, sales and warehouse tables."""

    HIGH_VALUE = "High Value"
    DEFAULT_BRAND = "Unknown Brand"
    DEDUP_KEYS = ["biz_id", "trans_date", "store_id"]

    # Configurable RFM thresholds (industry-style tiers).
    # Recency in days: score 3 if <= R_HIGH_DAYS, 2 if <= R_MID_DAYS, else 1.
    # Frequency (avg monthly transactions): score 3 if >= F_HIGH, 2 if >= F_MID, else 1.
    # Monetary (avg monthly amount): score 3 if >= M_HIGH, 2 if >= M_MID, else 1.
    THRESHOLDS = {
        "R_HIGH_DAYS": 30,
        "R_MID_DAYS": 90,
        "F_HIGH": 4.0,
        "F_MID": 2.0,
        "M_HIGH": 3000.0,
        "M_MID": 1000.0,
    }

    # Segment lookup keyed by (R==3)*4 + (F==3)*2 + (M==3)*1
    SEGMENT_BY_CODE = {
        7: "High-Value Customer",
        3: "Important Retention Customer",
        5: "Important Development Customer",
        1: "Important Recovery Customer",
        6: "General Value Customer",
        2: "General Retained Customer",
        4: "General Development Customer",
        0: "General New Customer",
    }

    STL_PERIOD = 12
    STL_SEASONAL_WINDOW = 7
    STL_INNER_ITER = 2
    GROWTH_RATIO = 1.1
    STABLE_RATIO = 0.9

    DETAIL_BASE_URL = "https://ops.retail-analytics.local/store-details"

    STORE_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
    ]
    SALES_COLUMNS = ["trans_date", "store_key", "amount", "biz_id"]
    WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]
    RESULT_COLUMNS = [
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
        "recency",
        "frequency",
        "monetary",
        "segment",
        "value_tag",
        "detail_link",
    ]

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self._processed_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        """Load the three source tables."""
        self._store_df = store_df.copy() if store_df is not None else None
        self._sales_df = sales_df.copy() if sales_df is not None else None
        self._warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def _ensure_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise ValueError("Data has not been loaded. Call load_data() first.")
        for name, df, cols in (
            ("store", self._store_df, self.STORE_COLUMNS),
            ("sales", self._sales_df, self.SALES_COLUMNS),
            ("warehouse", self._warehouse_df, self.WAREHOUSE_COLUMNS),
        ):
            missing = [c for c in cols if c not in df.columns]
            if missing:
                raise ValueError(f"{name} table is missing columns: {missing}")

    @staticmethod
    def _is_blank(value):
        if value is None:
            return True
        if not isinstance(value, str) and pd.isna(value):
            return True
        return str(value).strip() == ""

    # -------------------------------------------------------- integration/cleanse
    def data_integration(self):
        """Join store, sales and warehouse tables, keep High Value stores, and cleanse."""
        self._ensure_loaded()

        stores = self._store_df[self.STORE_COLUMNS].copy()
        stores["brand_name"] = stores["brand_name"].apply(
            lambda v: self.DEFAULT_BRAND if self._is_blank(v) else str(v).strip()
        )
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores = stores[stores["a_value_type"] == self.HIGH_VALUE]
        stores = stores.drop_duplicates(subset=["store_key"])

        sales = self._sales_df[self.SALES_COLUMNS].copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount", "trans_date"])

        warehouse = self._warehouse_df[self.WAREHOUSE_COLUMNS].drop_duplicates(subset=["biz_id"])

        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering
        merged = merged[merged["amount"] > 0]
        merged = merged[merged["opening_date"].notna()]
        merged = merged[merged["trans_date"] >= merged["opening_date"]]

        # Deduplication: keep the latest record per composite key
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(subset=self.DEDUP_KEYS, keep="first")
        merged = merged.reset_index(drop=True)

        ordered = [c for c in self.RESULT_COLUMNS if c in merged.columns and c not in (
            "recency", "frequency", "monetary", "segment", "value_tag", "detail_link")]
        return merged[ordered]

    # ------------------------------------------------------------- RFM metrics
    def _prepare_input(self, df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        return data.dropna(subset=["trans_date", "amount"])

    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        cols = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)
        data = self._prepare_input(df)
        if data.empty:
            return pd.DataFrame(columns=cols)

        now = pd.Timestamp(datetime.now())
        rows = []
        for store_id, group in data.groupby("store_id"):
            first = group["trans_date"].min()
            last = group["trans_date"].max()
            recency = max(0, int((now - last).days))
            months = max(1.0, (last - first).days / 30.0)
            frequency = len(group) / months
            monetary = float(group["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": recency,
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    # ------------------------------------------------------ STL decomposition
    @staticmethod
    def _next_odd(value):
        v = int(math.ceil(value))
        return v if v % 2 == 1 else v + 1

    @staticmethod
    def _moving_average(x, window):
        return np.convolve(x, np.ones(window) / window, mode="valid")

    @staticmethod
    def _loess(x, y, span, x_eval=None):
        """Local linear loess with tricube weights over the `span` nearest points."""
        x = np.asarray(x, dtype=float)
        y = np.asarray(y, dtype=float)
        if x_eval is None:
            x_eval = x
        x_eval = np.asarray(x_eval, dtype=float)
        n = len(x)
        k = min(max(int(span), 2), n)
        out = np.empty(len(x_eval))
        for j, x0 in enumerate(x_eval):
            d = np.abs(x - x0)
            near = np.argsort(d, kind="mergesort")[:k]
            dn = d[near]
            h = dn.max()
            if h <= 0:
                w = np.ones(k)
            else:
                w = (1.0 - np.clip(dn / h, 0.0, 1.0) ** 3) ** 3
            ys = y[near]
            xs = x[near] - x0
            if w.sum() <= 1e-12:
                out[j] = ys.mean()
                continue
            if np.ptp(xs) == 0:
                out[j] = np.average(ys, weights=w)
                continue
            design = np.column_stack([np.ones(k), xs])
            sw = np.sqrt(w)
            beta = np.linalg.lstsq(design * sw[:, None], ys * sw, rcond=None)[0]
            out[j] = beta[0]
        return out

    @classmethod
    def _stl_components(cls, y):
        """Simplified STL decomposition. Returns (trend, seasonal, residual) arrays."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty
        if n < 6:
            trend = np.full(n, float(np.mean(y)))
            return trend, np.zeros(n), y - trend

        period = max(2, min(cls.STL_PERIOD, n // 3))
        trend_window = cls._next_odd(
            1.5 * period / (1.0 - 1.5 / cls.STL_SEASONAL_WINDOW)
        )
        trend_window = max(3, trend_window)

        x = np.arange(n, dtype=float)
        trend = np.zeros(n)
        seasonal = np.zeros(n)
        for _ in range(cls.STL_INNER_ITER):
            detrended = y - trend
            cycle = np.zeros(n)
            for k in range(period):
                idx = np.arange(k, n, period)
                cycle[idx] = cls._loess(
                    idx.astype(float), detrended[idx], cls.STL_SEASONAL_WINDOW
                )
            low = cls._moving_average(cycle, period)
            low = cls._moving_average(low, period)
            low = cls._moving_average(low, 3)
            pad = n - len(low)
            left = pad // 2
            low = np.pad(low, (left, pad - left), mode="edge")
            seasonal = cycle - low
            deseasonal = y - seasonal
            trend = cls._loess(x, deseasonal, trend_window)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """Return one row per store with the latest trend, seasonal and residual values."""
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)
        data = self._prepare_input(df)
        if data.empty:
            return pd.DataFrame(columns=cols)

        rows = []
        for store_id, group in data.groupby("store_id"):
            series = group.set_index("trans_date")["amount"].sort_index()
            monthly = series.resample("MS").sum()
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_components(y)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store with value_tag."""
        cols = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=cols)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            dec = decomp_df[["store_id", "trend"]].drop_duplicates(subset=["store_id"])
        else:
            dec = pd.DataFrame(columns=["store_id", "trend"])
        merged = base.merge(dec, on="store_id", how="left")

        monetary = merged["monetary"].astype(float).to_numpy()
        trend = merged["trend"].astype(float).fillna(pd.Series(monetary)).to_numpy()
        tags = np.select(
            [trend > monetary * self.GROWTH_RATIO, trend >= monetary * self.STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].to_numpy(), "value_tag": tags}, columns=cols)

    # ------------------------------------------------------------ segmentation
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        out = rfm_df.copy()
        extra = ["R_score", "F_score", "M_score", "segment"]
        if out.empty:
            for c in extra:
                out[c] = pd.Series(dtype=object)
            return out

        t = self.THRESHOLDS
        rec = out["recency"].astype(float)
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        out["R_score"] = np.select(
            [rec <= t["R_HIGH_DAYS"], rec <= t["R_MID_DAYS"]], [3, 2], default=1
        ).astype(int)
        out["F_score"] = np.select(
            [freq >= t["F_HIGH"], freq >= t["F_MID"]], [3, 2], default=1
        ).astype(int)
        out["M_score"] = np.select(
            [mon >= t["M_HIGH"], mon >= t["M_MID"]], [3, 2], default=1
        ).astype(int)

        code = (
            (out["R_score"] == 3).astype(int) * 4
            + (out["F_score"] == 3).astype(int) * 2
            + (out["M_score"] == 3).astype(int)
        )
        out["segment"] = code.map(self.SEGMENT_BY_CODE)
        return out

    # ------------------------------------------------------------ full pipeline
    def process_all(self):
        """Run the whole pipeline; returns one row per transaction."""
        data = self.data_integration()
        if data.empty:
            empty = pd.DataFrame(columns=self.RESULT_COLUMNS)
            empty["trans_date"] = pd.to_datetime(empty["trans_date"])
            self._processed_df = empty
            return empty.copy()

        base = data[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        result = data.merge(
            segmented[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        dates = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = (
            self.DETAIL_BASE_URL
            + "/stores/"
            + result["store_id"].astype(str)
            + "/transactions/"
            + dates
            + "?biz_id="
            + result["biz_id"].astype(str)
        )

        result = result.reset_index(drop=True)
        result = result[self.RESULT_COLUMNS]
        self._processed_df = result
        return result.copy()
