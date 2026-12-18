"""Data cleansing, feature engineering, RFM segmentation and value tagging."""

from datetime import datetime
from urllib.parse import urlencode

import numpy as np
import pandas as pd


class DataProcessor:
    """Processes loaded store, sales and warehouse tables for high-value store analytics."""

    DEFAULT_BRAND = "Unknown Brand"
    TARGET_VALUE_TYPE = "High Value"
    SEASONAL_PERIOD = 12
    TREND_TOLERANCE = 0.01
    DETAIL_BASE_URL = "https://ops.example.internal/high-value-stores"

    # Configurable industry thresholds
    # Recency: days since last transaction; smaller is better.
    RECENCY_THRESHOLDS = {"high": 90, "medium": 365}
    # Frequency: average monthly transactions; larger is better.
    FREQUENCY_THRESHOLDS = {"high": 2.0, "medium": 1.0}
    # Monetary: average monthly transaction amount; larger is better.
    MONETARY_THRESHOLDS = {"high": 3000.0, "medium": 1000.0}

    # Key: (R is score 3, F is score 3, M is score 3)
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
    PROCESSED_EXTRA_COLUMNS = [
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

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("Data not loaded; call load_data() first.")

    # ------------------------------------------------------------------
    # Integration (multi-table join and high-value filter)
    # ------------------------------------------------------------------
    def data_integration(self):
        """Join store dimension, sales details and warehouse info for high-value stores.

        store dimension <-> sales details on store_key,
        sales details  <-> warehouse info on biz_id.
        Returns the joined rows with all their columns (no cleansing applied).
        """
        self._check_loaded()

        store = self.store_df[self.store_df["a_value_type"] == self.TARGET_VALUE_TYPE]
        store = store.copy()

        sales = self.sales_df.copy()
        if "store_id" in sales.columns:
            # Keep the sales-side identifier without clashing with the store dimension's store_id
            sales = sales.rename(columns={"store_id": "sales_store_id"})

        wh = self.warehouse_df.drop_duplicates(subset=["biz_id"])

        merged = store.merge(sales, on="store_key", how="inner")
        merged = merged.merge(wh, on="biz_id", how="left")
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Cleansing and deduplication
    # ------------------------------------------------------------------
    def cleanse_data(self, df):
        """Missing-value handling, outlier filtering and deduplication."""
        if df is None or df.empty:
            return df

        data = df.copy()

        # Missing value handling: default brand name
        brand = data["brand_name"]
        missing = brand.isna() | brand.astype(str).str.strip().eq("")
        data.loc[missing, "brand_name"] = self.DEFAULT_BRAND

        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        # Missing value handling: remove NULL amounts (and unparseable dates)
        data = data.dropna(subset=["amount", "trans_date"])

        # Outlier filtering: non-positive amounts or dates before store opening
        data = data[(data["amount"] > 0) & (data["trans_date"] >= data["opening_date"])]

        # Deduplication on biz_id + trans_date + store_id, keeping the first row
        # after sorting by trans_date in descending order.
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return data.reset_index(drop=True)

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    @staticmethod
    def _prepare_transactions(df):
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        return data

    def calculate_rfm_metrics(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        data = self._prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        grouped = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(
            lower=1.0
        )
        grouped["recency"] = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(float)
        grouped["frequency"] = grouped["txn_count"].astype(float) / months
        grouped["monetary"] = grouped["total_amount"].astype(float) / months
        return grouped[self.RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Time series decomposition (STL-style, implemented with numpy/pandas)
    # ------------------------------------------------------------------
    def time_series_decomposition(self, df):
        """Decompose each store's monthly average transaction amount.

        Returns one row per store with:
          trend    - slope (currency units per month) of the STL trend component
          seasonal - last seasonal component value
          residual - last residual component value
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=self.DECOMP_COLUMNS)

        data = self._prepare_transactions(df)
        if data.empty:
            return pd.DataFrame(columns=self.DECOMP_COLUMNS)

        rows = []
        for store_id, g in data.groupby("store_id"):
            monthly = (
                g.set_index("trans_date")["amount"]
                .sort_index()
                .resample("MS")
                .mean()
            )
            monthly = monthly.interpolate(limit_direction="both")
            y = monthly.to_numpy(dtype=float)
            if len(y) == 0 or np.isnan(y).any():
                continue
            trend, seasonal, residual = self._stl_decompose(y, self.SEASONAL_PERIOD)
            x = np.arange(len(y), dtype=float)
            slope = float(np.polyfit(x, trend, 1)[0]) if len(y) >= 2 else 0.0
            rows.append(
                {
                    "store_id": store_id,
                    "trend": slope,
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=self.DECOMP_COLUMNS)

    @classmethod
    def _stl_decompose(cls, y, period):
        """Simplified STL: inner loop of cycle-subseries LOESS, low-pass filter and trend LOESS."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        x = np.arange(n, dtype=float)

        if n < 2 * period:
            if n >= 2:
                coef = np.polyfit(x, y, 1)
                trend = np.polyval(coef, x)
            else:
                trend = y.copy()
            seasonal = np.zeros(n)
            residual = y - trend - seasonal
            return trend, seasonal, residual

        seasonal_span = 7
        trend_span = cls._odd(int(np.ceil(1.5 * period / (1 - 1.5 / seasonal_span))))
        low_span = cls._odd(period)

        trend = np.zeros(n)
        seasonal = np.zeros(n)
        for _ in range(2):
            detrended = y - trend
            cycle = np.zeros(n)
            for j in range(period):
                idx = np.arange(j, n, period)
                sub_x = np.arange(len(idx), dtype=float)
                cycle[idx] = cls._loess(sub_x, detrended[idx], sub_x, seasonal_span)

            low = cls._rolling_mean(cycle, period)
            low = cls._rolling_mean(low, period)
            low = cls._rolling_mean(low, 3)
            low = cls._loess(x, low, x, low_span)

            seasonal = cycle - low
            trend = cls._loess(x, y - seasonal, x, trend_span)

        residual = y - trend - seasonal
        return trend, seasonal, residual

    @staticmethod
    def _odd(value):
        value = int(value)
        return value if value % 2 == 1 else value + 1

    @staticmethod
    def _rolling_mean(values, window):
        return (
            pd.Series(np.asarray(values, dtype=float))
            .rolling(window=int(window), center=True, min_periods=1)
            .mean()
            .to_numpy(dtype=float)
        )

    @staticmethod
    def _loess(x, y, x_eval, span):
        """Local linear regression with tricube weights over the nearest `span` points."""
        x = np.asarray(x, dtype=float)
        y = np.asarray(y, dtype=float)
        x_eval = np.asarray(x_eval, dtype=float)
        n = len(x)
        k = max(1, min(int(span), n))
        out = np.empty(len(x_eval), dtype=float)
        for i, xe in enumerate(x_eval):
            dist = np.abs(x - xe)
            nearest = np.argsort(dist, kind="mergesort")[:k]
            d = dist[nearest]
            h = d.max() * 1.001 + 1e-12
            w = np.clip(1.0 - (d / h) ** 3, 0.0, None) ** 3
            xs = x[nearest]
            ys = y[nearest]
            sw = w.sum()
            if sw <= 0:
                out[i] = ys.mean()
                continue
            mx = (w * xs).sum() / sw
            my = (w * ys).sum() / sw
            vx = (w * (xs - mx) ** 2).sum()
            if vx < 1e-12:
                out[i] = my
            else:
                b = (w * (xs - mx) * (ys - my)).sum() / vx
                out[i] = my + b * (xe - mx)
        return out

    # ------------------------------------------------------------------
    # Value tags
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=self.TAG_COLUMNS)

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            base = base.merge(decomp_df[["store_id", "trend"]], on="store_id", how="left")
        else:
            base["trend"] = np.nan

        monetary = base["monetary"].astype(float)
        trend = base["trend"].astype(float)
        rel = (trend / monetary.replace(0, np.nan)).fillna(0.0).to_numpy()

        tags = np.select(
            [rel > self.TREND_TOLERANCE, rel < -self.TREND_TOLERANCE],
            ["Growth High Value", "Potential High Value"],
            default="Stable High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def rfm_segmentation(self, rfm_df):
        df = rfm_df.copy()
        if df.empty:
            for col in ["R_score", "F_score", "M_score"]:
                df[col] = pd.Series(dtype=int)
            df["segment"] = pd.Series(dtype=object)
            return df

        rec = df["recency"].astype(float).to_numpy()
        freq = df["frequency"].astype(float).to_numpy()
        mon = df["monetary"].astype(float).to_numpy()

        r_score = np.select(
            [rec <= self.RECENCY_THRESHOLDS["high"], rec <= self.RECENCY_THRESHOLDS["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        f_score = np.select(
            [freq >= self.FREQUENCY_THRESHOLDS["high"], freq >= self.FREQUENCY_THRESHOLDS["medium"]],
            [3, 2],
            default=1,
        ).astype(int)
        m_score = np.select(
            [mon >= self.MONETARY_THRESHOLDS["high"], mon >= self.MONETARY_THRESHOLDS["medium"]],
            [3, 2],
            default=1,
        ).astype(int)

        df["R_score"] = r_score
        df["F_score"] = f_score
        df["M_score"] = m_score

        segments = [
            self.SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        df["segment"] = segments
        return df

    def segment_statistics(self, df):
        """Store count and transaction amount proportions per segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        labels = list(self.SEGMENT_MAP.values())
        stats = (
            df.groupby("segment")
            .agg(
                store_count=("store_id", "nunique"),
                amount_total=("amount", "sum"),
            )
            .reindex(labels, fill_value=0)
            .reset_index()
        )
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = (
            stats["amount_total"] / total_amount if total_amount else 0.0
        )
        return stats[columns]

    def filter_by_segment(self, df, segment):
        if df is None or df.empty:
            return df
        return df[df["segment"] == segment].reset_index(drop=True)

    def filter_by_date_range(self, df, start=None, end=None):
        if df is None or df.empty:
            return df
        result = df.copy()
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        if start is not None:
            result = result[result["trans_date"] >= pd.Timestamp(start)]
        if end is not None:
            result = result[result["trans_date"] < pd.Timestamp(end) + pd.Timedelta(days=1)]
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    def _build_detail_link(self, store_id, trans_date, biz_id):
        query = urlencode(
            [
                ("store_id", str(store_id)),
                ("trans_date", pd.Timestamp(trans_date).strftime("%Y-%m-%d")),
                ("biz_id", str(biz_id)),
            ]
        )
        return f"{self.DETAIL_BASE_URL}/detail?{query}"

    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        joined = self.data_integration()
        df = self.cleanse_data(joined)
        extra = self.PROCESSED_EXTRA_COLUMNS

        if df is None or df.empty:
            return pd.DataFrame(columns=list(joined.columns) + extra)

        base = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(base)
        decomp = self.time_series_decomposition(base)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)[["store_id", "recency", "frequency", "monetary", "segment"]]

        merged = df.merge(seg, on="store_id", how="left")
        merged = merged.merge(tags, on="store_id", how="left")
        merged["trans_date"] = pd.to_datetime(merged["trans_date"])
        merged["detail_link"] = [
            self._build_detail_link(s, d, b)
            for s, d, b in zip(merged["store_id"], merged["trans_date"], merged["biz_id"])
        ]
        return merged.reset_index(drop=True)
