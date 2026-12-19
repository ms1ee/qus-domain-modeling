"""Data integration, cleansing, feature engineering, RFM segmentation and STL-based tagging."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the end-to-end analytics pipeline on the loaded simulated tables."""

    HIGH_VALUE_TYPE = "High Value"
    DEFAULT_BRAND = "Unknown Brand"
    DEFAULT_WAREHOUSE = "Unknown Warehouse"
    DETAIL_URL_TEMPLATE = "https://retail-ops.local/store/{store_id}/transactions/{trans_date}"

    # (R_high, F_high, M_high) -> segment name. A dimension is "high" only at score 3.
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

    REQUIRED_STORE_COLUMNS = [
        "store_key", "store_id", "brand_name", "org_path",
        "private_domain_type", "opening_date", "a_value_type",
    ]
    REQUIRED_SALES_COLUMNS = ["trans_date", "store_key", "store_id", "amount", "biz_id"]
    REQUIRED_WAREHOUSE_COLUMNS = ["biz_id", "git_repo"]

    RFM_COLUMNS = ["store_id", "recency", "frequency", "monetary"]
    PROCESSED_COLUMNS = [
        "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
        "opening_date", "a_value_type", "trans_date", "amount", "biz_id", "git_repo",
        "recency", "frequency", "monetary", "segment", "value_tag", "detail_link",
    ]

    def __init__(self, rfm_thresholds=None, stl_period=12):
        # Configurable industry thresholds.
        # recency: days, lower is better -> (score-3 max days, score-2 max days)
        # frequency: avg monthly transactions, higher is better -> (score-3 min, score-2 min)
        # monetary: avg monthly amount, higher is better -> (score-3 min, score-2 min)
        self.rfm_thresholds = {
            "recency": (30, 90),
            "frequency": (2.0, 1.0),
            "monetary": (2000.0, 500.0),
        }
        if rfm_thresholds:
            self.rfm_thresholds.update(rfm_thresholds)
        self.stl_period = int(stl_period)
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self._check_columns(store_df, self.REQUIRED_STORE_COLUMNS, "store")
        self._check_columns(sales_df, self.REQUIRED_SALES_COLUMNS, "sales")
        self._check_columns(warehouse_df, self.REQUIRED_WAREHOUSE_COLUMNS, "warehouse")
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

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------ #
    # Integration (joins and conditional filtering only)
    # ------------------------------------------------------------------ #
    def data_integration(self):
        """Join the store dimension, sales detail and warehouse tables.

        Retains only stores with a_value_type='High Value'. Returns all columns of the joined rows.
        """
        self._check_loaded()

        # Store dimension: keep high-value stores only, one row per store_key.
        store = self._store_df.copy()
        store["store_key"] = store["store_key"].astype(str).str.strip()
        type_norm = store["a_value_type"].astype(str).str.strip().str.lower()
        store = store[type_norm == self.HIGH_VALUE_TYPE.lower()]
        store = store.drop_duplicates(subset=["store_key"], keep="first")

        # Sales detail: type conversion only.
        sales = self._sales_df.copy()
        sales["store_key"] = sales["store_key"].astype(str).str.strip()
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce").dt.normalize()

        # Join sales detail with store dimension via store_key.
        # The store dimension is the authoritative source of store_id.
        sales = sales.drop(columns=["store_id"], errors="ignore")
        merged = sales.merge(store, on="store_key", how="inner")

        # Join with warehouse information via biz_id.
        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"], keep="first")
        merged = merged.merge(warehouse[["biz_id", "git_repo"]], on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(self.DEFAULT_WAREHOUSE)

        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Cleansing and deduplication
    # ------------------------------------------------------------------ #
    def _cleanse(self, df):
        """Missing-value handling, outlier filtering and deduplication on integrated rows."""
        if len(df) == 0:
            return df.reset_index(drop=True)
        data = df.copy()

        # Missing brand names.
        data["brand_name"] = data["brand_name"].apply(self._fill_brand)
        data["opening_date"] = pd.to_datetime(data["opening_date"], errors="coerce")

        # Remove NULL amounts and NULL dates.
        data = data.dropna(subset=["amount", "trans_date"])

        # Outlier filtering: non-positive amounts and transactions before the store opening date.
        data = data[(data["amount"] > 0) & (data["trans_date"] >= data["opening_date"])]

        # Deduplication on biz_id + trans_date + store_id, keeping the latest record.
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        return data.reset_index(drop=True)

    def _fill_brand(self, value):
        if isinstance(value, str) and value.strip():
            return value.strip()
        return self.DEFAULT_BRAND

    # ------------------------------------------------------------------ #
    # RFM metrics
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """df columns: store_id, trans_date, amount -> one row per store: store_id, recency, frequency, monetary."""
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if len(data) == 0:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        grouped = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            tx_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        now = pd.Timestamp(datetime.now())
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0).astype(int)

        result = pd.DataFrame(
            {
                "store_id": grouped["store_id"].values,
                "recency": recency.values,
                "frequency": (grouped["tx_count"] / months).values.astype(float),
                "monetary": (grouped["total_amount"] / months).values.astype(float),
            }
        )
        return result[self.RFM_COLUMNS].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # STL time-series decomposition
    # ------------------------------------------------------------------ #
    def time_series_decomposition(self, df):
        """df columns: store_id, trans_date, amount -> one row per store: store_id, trend, seasonal, residual."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, group in data.groupby("store_id"):
            monthly = (
                group.set_index("trans_date")["amount"]
                .resample("MS")
                .sum()
                .astype(float)
            )
            y = monthly.values
            trend, seasonal, residual = self._stl(y, self.stl_period)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        if not rows:
            return pd.DataFrame(columns=columns)
        return pd.DataFrame(rows, columns=columns)

    def _stl(self, y, period):
        """Simplified STL decomposition (loess-based) returning (trend, seasonal, residual) arrays."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty
        if n == 1:
            zeros = np.zeros(1)
            return y.copy(), zeros, zeros.copy()

        if n < 2 * period:
            trend = self._loess(y, self._odd(min(n, 7)))
            seasonal = np.zeros(n)
            residual = y - trend - seasonal
            return trend, seasonal, residual

        seasonal = np.zeros(n)
        trend = np.zeros(n)
        for _ in range(2):  # inner loop iterations
            detrended = y - trend
            cycle = np.zeros(n)
            for k in range(period):
                idx = np.arange(k, n, period)
                sub = detrended[idx]
                if len(sub) >= 3:
                    cycle[idx] = self._loess(sub, self._odd(7))
                else:
                    cycle[idx] = sub.mean()
            low = self._moving_average(cycle, period)
            low = self._moving_average(low, period)
            low = self._moving_average(low, 3)
            seasonal = cycle - low
            deseasonalized = y - seasonal
            trend = self._loess(deseasonalized, self._odd(int(1.5 * period) + 1))
        residual = y - trend - seasonal
        return trend, seasonal, residual

    @staticmethod
    def _odd(value):
        value = max(3, int(value))
        return value if value % 2 == 1 else value + 1

    @staticmethod
    def _moving_average(x, window):
        x = np.asarray(x, dtype=float)
        if len(x) == 0:
            return x.copy()
        window = max(1, int(window))
        left = window // 2
        right = window - 1 - left
        padded = np.pad(x, (left, right), mode="edge")
        return np.convolve(padded, np.ones(window) / window, mode="valid")

    @staticmethod
    def _loess(y, span):
        """Local linear regression with tricube weights, evaluated at each point."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            return y.copy()
        half = max(1, int(span) // 2)
        h = half + 1
        x = np.arange(n, dtype=float)
        out = np.empty(n)
        for i in range(n):
            lo = max(0, i - half)
            hi = min(n, i + half + 1)
            xs = x[lo:hi] - i
            ys = y[lo:hi]
            w = (1.0 - (np.abs(xs) / h) ** 3) ** 3
            w = np.clip(w, 0.0, None)
            W = w.sum()
            if W <= 0:
                out[i] = y[i]
                continue
            Sx = (w * xs).sum()
            Sxx = (w * xs * xs).sum()
            Sy = (w * ys).sum()
            Sxy = (w * xs * ys).sum()
            D = W * Sxx - Sx * Sx
            if abs(D) < 1e-9 * max(1.0, W * W):
                out[i] = Sy / W
            else:
                out[i] = (Sxx * Sy - Sx * Sxy) / D
        return out

    # ------------------------------------------------------------------ #
    # Value tags
    # ------------------------------------------------------------------ #
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary value with STL trend into value_tag per store."""
        if rfm_df is None or len(rfm_df) == 0:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and len(decomp_df) > 0:
            trend = decomp_df[["store_id", "trend"]]
            merged = base.merge(trend, on="store_id", how="left")
        else:
            merged = base.assign(trend=0.0)
        merged["trend"] = merged["trend"].fillna(0.0)

        monetary = merged["monetary"].astype(float).values
        trend_vals = merged["trend"].astype(float).values
        ratio = np.where(monetary > 0, trend_vals / np.where(monetary > 0, monetary, 1.0), 0.0)
        tags = np.select(
            [ratio >= 1.05, ratio >= 0.95],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3) and segment to the RFM table."""
        out = rfm_df.copy()
        if len(out) == 0:
            for col in ["R_score", "F_score", "M_score", "segment"]:
                out[col] = pd.Series(dtype=object)
            return out

        rec_high, rec_mid = self.rfm_thresholds["recency"]
        freq_high, freq_mid = self.rfm_thresholds["frequency"]
        mon_high, mon_mid = self.rfm_thresholds["monetary"]

        rec = out["recency"].astype(float).values
        freq = out["frequency"].astype(float).values
        mon = out["monetary"].astype(float).values

        r_score = np.select([rec <= rec_high, rec <= rec_mid], [3, 2], default=1)
        f_score = np.select([freq >= freq_high, freq >= freq_mid], [3, 2], default=1)
        m_score = np.select([mon >= mon_high, mon >= mon_mid], [3, 2], default=1)

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = [
            self.SEGMENT_MAP[(int(r) == 3, int(f) == 3, int(m) == 3)]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline on the loaded data; returns one row per transaction."""
        integrated = self.data_integration()
        data = self._cleanse(integrated)
        if len(data) == 0:
            self.processed_df = pd.DataFrame(columns=self.PROCESSED_COLUMNS)
            return self.processed_df

        rfm = self.calculate_rfm_metrics(data)
        decomp = self.time_series_decomposition(data)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        store_info = seg[["store_id", "recency", "frequency", "monetary", "segment"]].merge(
            tags, on="store_id", how="left"
        )
        result = data.merge(store_info, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        date_strings = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            self.DETAIL_URL_TEMPLATE.format(store_id=s, trans_date=d)
            for s, d in zip(result["store_id"], date_strings)
        ]
        result = result.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.processed_df = result[self.PROCESSED_COLUMNS]
        return self.processed_df
