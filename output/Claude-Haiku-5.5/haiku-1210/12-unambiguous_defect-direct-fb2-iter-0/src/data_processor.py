"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND = "Unknown Brand"
DEFAULT_RELEVANT_PRIVATE_DOMAIN_TYPES = [
    "Member Community",
    "Mini Program Mall",
    "Live Streaming Room",
]
DEFAULT_GROWTH_THRESHOLD = 0.05

SEGMENT_MAP = {
    # (R high, F high, M high) -> segment
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}

PROCESSED_COLUMNS = [
    "store_key", "store_id", "brand_name", "org_path", "private_domain_type",
    "a_value_type", "opening_date", "biz_id", "trans_date", "amount", "git_repo",
    "recency", "frequency", "monetary", "R_score", "F_score", "M_score",
    "segment", "value_tag", "detail_link",
]


class DataProcessor:
    """Runs the analytics pipeline over the loaded simulated tables.

    rfm_thresholds (optional) is a dict:
        {"recency": (r_high_cut, r_mid_cut),      # score 3 if recency <= r_high_cut, 2 if <= r_mid_cut
         "frequency": (f_mid_cut, f_high_cut),    # score 3 if freq >= f_high_cut, 2 if >= f_mid_cut
         "monetary": (m_mid_cut, m_high_cut)}     # score 3 if monetary >= m_high_cut, 2 if >= m_mid_cut
    When omitted, tercile cut-offs of the data are used.
    """

    def __init__(self, relevant_private_domain_types=None, rfm_thresholds=None,
                 growth_threshold=DEFAULT_GROWTH_THRESHOLD):
        self.relevant_types = list(
            relevant_private_domain_types or DEFAULT_RELEVANT_PRIVATE_DOMAIN_TYPES
        )
        self.rfm_thresholds = rfm_thresholds
        self.growth_threshold = float(growth_threshold)
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        if store_df is None or sales_df is None or warehouse_df is None:
            raise ValueError("store_df, sales_df and warehouse_df must not be None")
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------------------------
    # Multi-table integration and filtering
    # ------------------------------------------------------------------
    def data_integration(self):
        self._check_loaded()
        stores = self.store_df.copy()
        # PRD 2.1 conditional filter: keep stores whose private domain type is relevant.
        if "private_domain_type" in stores.columns:
            stores = stores[stores["private_domain_type"].isin(self.relevant_types)]

        sales = self.sales_df.copy()
        if "store_id" in sales.columns and "store_id" in stores.columns:
            sales = sales.drop(columns=["store_id"])

        # Store dimension <-> sales detail via store_key.
        merged = sales.merge(stores, on="store_key", how="inner")
        # Sales detail <-> warehouse via biz_id (left: keeps every sales row).
        merged = merged.merge(self.warehouse_df, on="biz_id", how="left")
        merged["trans_date"] = pd.to_datetime(merged["trans_date"])
        if "opening_date" in merged.columns:
            merged["opening_date"] = pd.to_datetime(merged["opening_date"])
        return merged.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Cleansing and deduplication
    # ------------------------------------------------------------------
    @staticmethod
    def _fill_brand(value):
        if value is None or pd.isna(value) or str(value).strip() == "":
            return DEFAULT_BRAND
        return value

    def cleanse_data(self, df):
        if df is None or df.empty:
            return df.copy() if df is not None else pd.DataFrame()
        out = df.copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"])
        if "brand_name" in out.columns:
            out["brand_name"] = out["brand_name"].apply(self._fill_brand)

        out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
        out = out[out["amount"].notna()]
        out = out[out["amount"] > 0]
        if "opening_date" in out.columns:
            out["opening_date"] = pd.to_datetime(out["opening_date"])
            out = out[out["trans_date"] >= out["opening_date"]]

        out = out.sort_values("trans_date", ascending=False)
        out = out.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        out = out.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return out

    # ------------------------------------------------------------------
    # RFM metrics
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        now = pd.Timestamp(datetime.now())

        agg = data.groupby("store_id").agg(
            first_date=("trans_date", "min"),
            last_date=("trans_date", "max"),
            txn_count=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        agg["recency"] = (now - agg["last_date"]).dt.days.clip(lower=0).astype(float)
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)
        agg["frequency"] = agg["txn_count"] / months
        agg["monetary"] = agg["total_amount"] / months
        return agg[columns].reset_index(drop=True)

    # ------------------------------------------------------------------
    # STL time-series decomposition
    # ------------------------------------------------------------------
    @staticmethod
    def _loess(values, window):
        """Local linear LOESS smoothing with tricube weights (numpy only)."""
        values = np.asarray(values, dtype=float)
        n = len(values)
        if n == 0:
            return values.copy()
        if n < 3:
            return np.full(n, values.mean())
        window = min(max(3, int(window)), n)
        x = np.arange(n, dtype=float)
        fitted = np.empty(n)
        for i in range(n):
            d = np.abs(x - x[i])
            nearest = np.argsort(d, kind="stable")[:window]
            h = d[nearest].max()
            if h <= 0:
                h = 1.0
            w = np.clip((1.0 - (d[nearest] / h) ** 3) ** 3, 0.0, None)
            if w.sum() <= 0:
                fitted[i] = values[nearest].mean()
                continue
            X = np.column_stack([np.ones(window), x[nearest] - x[i]])
            sw = np.sqrt(w)
            beta, *_ = np.linalg.lstsq(X * sw[:, None], values[nearest] * sw, rcond=None)
            fitted[i] = beta[0]
        return fitted

    def _stl(self, y):
        """Simplified STL decomposition returning (trend, seasonal, residual)."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n < 4:
            if n >= 2:
                coef = np.polyfit(np.arange(n, dtype=float), y, 1)
                trend = np.polyval(coef, np.arange(n, dtype=float))
            else:
                trend = y.copy()
            seasonal = np.zeros(n)
            residual = y - trend
            return trend, seasonal, residual

        period = max(2, min(12, n // 2))
        seasonal_win = 7
        trend_win = int(np.ceil(1.5 * period / (1 - 1.5 / seasonal_win)))
        if trend_win % 2 == 0:
            trend_win += 1
        trend_win = max(3, min(trend_win, n if n % 2 == 1 else n - 1))

        trend = np.zeros(n)
        seasonal = np.zeros(n)
        for _ in range(2):
            detrended = y - trend
            cycle = np.zeros(n)
            for k in range(period):
                idx = np.arange(k, n, period)
                if len(idx) == 0:
                    continue
                cycle[idx] = self._loess(detrended[idx], seasonal_win)
            low = pd.Series(cycle).rolling(period, center=True, min_periods=1).mean()
            low = low.rolling(period, center=True, min_periods=1).mean()
            low = low.rolling(3, center=True, min_periods=1).mean().to_numpy()
            low_smooth = self._loess(low, seasonal_win)
            seasonal = cycle - low_smooth
            deseasonalized = y - seasonal
            trend = self._loess(deseasonalized, trend_win)

        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        rows = []
        for store_id, g in data.groupby("store_id"):
            series = g.set_index("trans_date")["amount"].astype(float).sort_index()
            monthly = series.resample("MS").mean()
            monthly = monthly.interpolate(limit_direction="both").ffill().bfill()
            y = monthly.to_numpy(dtype=float)

            trend, seasonal, residual = self._stl(y)
            n = len(y)
            slope = float(np.polyfit(np.arange(n, dtype=float), trend, 1)[0]) if n >= 2 else 0.0
            scale = float(np.mean(np.abs(y))) if n else 0.0
            relative_trend = slope / scale if scale > 0 else 0.0
            if not np.isfinite(relative_trend):
                relative_trend = 0.0

            rows.append({
                "store_id": store_id,
                "trend": float(relative_trend),  # relative monthly slope of the STL trend component
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------
    # High-value attribute labels
    # ------------------------------------------------------------------
    def generate_value_tags(self, rfm_df, decomp_df):
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        trend_map = {}
        if decomp_df is not None and not decomp_df.empty:
            trend_map = dict(zip(decomp_df["store_id"], decomp_df["trend"]))
        median_monetary = float(rfm_df["monetary"].median())

        rows = []
        for store_id, monetary in zip(rfm_df["store_id"], rfm_df["monetary"]):
            t = trend_map.get(store_id, 0.0)
            if t is None or not np.isfinite(t):
                t = 0.0
            if t > self.growth_threshold:
                tag = "Growth High Value"
            elif t < -self.growth_threshold:
                tag = "Potential High Value"
            elif monetary >= median_monetary:
                tag = "Stable High Value"
            else:
                tag = "Potential High Value"
            rows.append({"store_id": store_id, "value_tag": tag})
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------
    # RFM segmentation
    # ------------------------------------------------------------------
    def _resolve_cutoffs(self, df):
        if self.rfm_thresholds:
            t = self.rfm_thresholds
            r_hi, r_mid = t["recency"]
            f_mid, f_hi = t["frequency"]
            m_mid, m_hi = t["monetary"]
        else:
            r_hi, r_mid = df["recency"].quantile([1 / 3, 2 / 3]).to_list()
            f_mid, f_hi = df["frequency"].quantile([1 / 3, 2 / 3]).to_list()
            m_mid, m_hi = df["monetary"].quantile([1 / 3, 2 / 3]).to_list()
        return float(r_hi), float(r_mid), float(f_mid), float(f_hi), float(m_mid), float(m_hi)

    def rfm_segmentation(self, rfm_df):
        extra = ["R_score", "F_score", "M_score", "segment"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=list(rfm_df.columns) + extra if rfm_df is not None else extra)

        df = rfm_df.copy()
        r_hi, r_mid, f_mid, f_hi, m_mid, m_hi = self._resolve_cutoffs(df)

        recency = df["recency"].astype(float)
        frequency = df["frequency"].astype(float)
        monetary = df["monetary"].astype(float)

        df["R_score"] = np.select([recency <= r_hi, recency <= r_mid], [3, 2], default=1)
        df["F_score"] = np.select([frequency >= f_hi, frequency >= f_mid], [3, 2], default=1)
        df["M_score"] = np.select([monetary >= m_hi, monetary >= m_mid], [3, 2], default=1)

        df["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(df["R_score"], df["F_score"], df["M_score"])
        ]
        return df.reset_index(drop=True)

    def segment_statistics(self, df=None):
        """Store-count and amount-contribution proportions per segment."""
        base = self.processed_df if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        if base is None or base.empty:
            return pd.DataFrame(columns=columns)

        total_stores = base["store_id"].nunique()
        total_amount = float(base["amount"].sum())
        stats = base.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_sum=("amount", "sum"),
        ).reset_index()
        stats["store_ratio"] = (stats["store_count"] / total_stores).round(4)
        if total_amount > 0:
            stats["amount_ratio"] = (stats["amount_sum"] / total_amount).round(4)
        else:
            stats["amount_ratio"] = 0.0
        stats["amount_sum"] = stats["amount_sum"].round(2)
        return stats[columns]

    @staticmethod
    def filter_by_segment(df, segment):
        return df[df["segment"] == segment].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Data detail link
    # ------------------------------------------------------------------
    @staticmethod
    def build_detail_link(git_repo, store_key, store_id, trans_date):
        """Repository URI carrying the warehouse repo, the store and the transaction date."""
        repo = str(git_repo).strip()
        date_str = pd.Timestamp(trans_date).strftime("%Y-%m-%d")
        return (
            f"git://{repo}/stores/{store_id}"
            f"?store_key={store_key}&trans_date={date_str}"
        )

    # ------------------------------------------------------------------
    # Full pipeline
    # ------------------------------------------------------------------
    def process_all(self):
        self._check_loaded()
        integrated = self.data_integration()
        cleaned = self.cleanse_data(integrated)
        if cleaned.empty:
            self.processed_df = pd.DataFrame(columns=PROCESSED_COLUMNS)
            return self.processed_df.copy()

        rfm = self.calculate_rfm_metrics(cleaned)
        decomp = self.time_series_decomposition(cleaned)
        tags = self.generate_value_tags(rfm, decomp)
        segmented = self.rfm_segmentation(rfm)

        store_level = segmented.merge(tags, on="store_id", how="left")
        result = cleaned.merge(store_level, on="store_id", how="left")

        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = [
            self.build_detail_link(repo, sk, sid, dt)
            for repo, sk, sid, dt in zip(
                result["git_repo"], result["store_key"], result["store_id"], result["trans_date"]
            )
        ]

        result = result.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self.processed_df = result
        return result.copy()
