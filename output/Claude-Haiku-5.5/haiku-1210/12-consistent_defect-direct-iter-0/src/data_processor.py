"""Data integration, cleansing, feature engineering, RFM segmentation and
value-tag generation for high-value retail store analytics."""

from datetime import datetime

import numpy as np
import pandas as pd

HIGH_VALUE_TYPES = ("High", "High Value")
VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
STL_PERIOD = 12  # monthly seasonality

# 8 segment types from combinations of (R, F, M) high/low flags.
# A dimension counts as "high" only when its score is 3.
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
SEGMENT_COLUMNS = RFM_COLUMNS + ["R_score", "F_score", "M_score", "segment"]


class DataProcessor:
    """Pipeline for cleansing, RFM analysis and value tagging."""

    # Configurable industry thresholds.
    #   recency_weeks : lower is better (weeks since last transaction)
    #   frequency     : monthly average transactions, higher is better
    #   monetary      : monthly average transaction amount, higher is better
    RFM_THRESHOLDS = {
        "recency_weeks": {"high": 4, "mid": 12},
        "frequency": {"high": 8, "mid": 4},
        "monetary": {"high": 5000.0, "mid": 2000.0},
    }
    GROWTH_RATIO = 1.05   # trend level at least 5% above average monthly amount
    STABLE_RATIO = 0.95   # trend level within [95%, 105%] of average

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ----------------------------------------------------------- loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.warehouse_df = (
            warehouse_df.copy() if warehouse_df is not None else pd.DataFrame()
        )

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    # ------------------------------------------------ integration & cleansing
    @staticmethod
    def _fill_brand(series):
        def clean(value):
            if pd.isna(value) or str(value).strip() == "":
                return DEFAULT_BRAND
            return str(value).strip()

        return series.map(clean)

    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._require_loaded()

        stores = self.store_df.copy()
        sales = self.sales_df.copy()
        warehouse = self.warehouse_df.copy()

        # Missing value handling for the store dimension.
        stores["brand_name"] = self._fill_brand(stores["brand_name"])
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        stores["a_value_type"] = stores["a_value_type"].astype(str).str.strip()
        stores["private_domain_type"] = (
            stores["private_domain_type"].astype(str).str.strip()
        )

        # Conditional filtering: high-value stores in the allowed private domains.
        stores = stores[
            stores["a_value_type"].isin(HIGH_VALUE_TYPES)
            & stores["private_domain_type"].isin(VALID_PRIVATE_DOMAIN_TYPES)
        ].copy()

        # Missing value handling and outlier filtering for sales.
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])
        sales = sales[sales["amount"] > 0].copy()

        warehouse = warehouse.drop_duplicates(subset=["biz_id"]).copy()

        # Multi-table join: store_key and biz_id.
        merged = sales.merge(stores, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="inner")

        # Outlier filtering that depends on the store opening date.
        merged = merged.dropna(subset=["trans_date"])
        merged = merged[merged["trans_date"] >= merged["opening_date"]]
        merged = merged[merged["amount"] > 0]

        # Deduplication on biz_id + trans_date + store_id, keeping the latest
        # record (sorted by trans_date descending, first row kept).
        merged = merged.sort_values("trans_date", ascending=False, kind="mergesort")
        merged = merged.drop_duplicates(
            subset=["biz_id", "trans_date", "store_id"], keep="first"
        )
        merged = merged.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        return merged

    # ------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency (days), frequency
        (average monthly transactions), monetary (average monthly amount)."""
        if df is None or df.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        grp = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        span_days = (grp["last_date"] - grp["first_date"]).dt.days.astype(float)
        months = np.maximum(span_days / 30.0, 1.0)
        recency = (now - grp["last_date"]).dt.days.clip(lower=0)

        result = pd.DataFrame(
            {
                "store_id": grp["store_id"].values,
                "recency": recency.astype(int).values,
                "frequency": (grp["tx_count"].astype(float) / months).values,
                "monetary": (grp["total_amount"].astype(float) / months).values,
            }
        )
        return result[RFM_COLUMNS]

    # ----------------------------------------------- time-series decomposition
    @staticmethod
    def _centered_ma(x, window):
        x = np.asarray(x, dtype=float)
        if window <= 1 or len(x) == 0:
            return x.copy()
        s = pd.Series(x)
        if window % 2 == 0:
            s = s.rolling(window, center=True, min_periods=1).mean()
            s = s.rolling(2, center=True, min_periods=1).mean()
        else:
            s = s.rolling(window, center=True, min_periods=1).mean()
        return s.to_numpy(dtype=float)

    @classmethod
    def _stl_decompose(cls, y, period):
        """Simplified additive STL: cycle-subseries smoothing for the seasonal
        component and moving-average smoothing for the trend component."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty.copy(), empty.copy()

        if n < 2 * period:
            trend = cls._centered_ma(y, min(3, n))
            seasonal = np.zeros(n)
            residual = y - trend
            return trend, seasonal, residual

        trend = cls._centered_ma(y, period)
        seasonal = np.zeros(n)
        for _ in range(2):  # inner iterations
            detrended = y - trend
            cycle = np.zeros(n)
            for k in range(period):
                idx = np.arange(k, n, period)
                cycle[idx] = detrended[idx].mean()
            cycle = cycle - cycle[:period].mean()  # center the seasonal component
            seasonal = cycle
            deseasoned = y - seasonal
            trend = cls._centered_ma(deseasoned, period)
            trend = cls._centered_ma(trend, 3)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """Return one row per store with the latest trend, seasonal and
        residual components of its monthly transaction amount series."""
        cols = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=cols)
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, g in data.groupby("store_id"):
            monthly = g.groupby("month")["amount"].sum()
            full_range = pd.period_range(
                monthly.index.min(), monthly.index.max(), freq="M"
            )
            series = monthly.reindex(full_range, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(series, STL_PERIOD)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=cols)

    # ------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine the RFM monetary level with the STL trend level to produce
        one value_tag per store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend_df = decomp_df[["store_id", "trend"]]
        else:
            trend_df = pd.DataFrame(columns=["store_id", "trend"])
        merged = base.merge(trend_df, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(merged["monetary"])

        monetary = merged["monetary"].to_numpy(dtype=float)
        trend = merged["trend"].to_numpy(dtype=float)
        safe_monetary = np.where(monetary > 0, monetary, np.nan)
        ratio = np.nan_to_num(trend / safe_monetary, nan=1.0)

        tags = np.select(
            [ratio >= self.GROWTH_RATIO, ratio >= self.STABLE_RATIO],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame(
            {"store_id": merged["store_id"].values, "value_tag": tags}
        )

    # ------------------------------------------------------ RFM segmentation
    def rfm_segmentation(self, rfm_df):
        """Score R, F, M in tiers 1-3 (3 = best) and assign a segment type."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=SEGMENT_COLUMNS)

        out = rfm_df.copy().reset_index(drop=True)
        t = self.RFM_THRESHOLDS

        weeks = out["recency"].to_numpy(dtype=float) / 7.0
        r_score = np.select(
            [
                weeks <= t["recency_weeks"]["high"],
                weeks <= t["recency_weeks"]["mid"],
            ],
            [3, 2],
            default=1,
        )

        freq = out["frequency"].to_numpy(dtype=float)
        f_score = np.select(
            [freq >= t["frequency"]["high"], freq >= t["frequency"]["mid"]],
            [3, 2],
            default=1,
        )

        mon = out["monetary"].to_numpy(dtype=float)
        m_score = np.select(
            [mon >= t["monetary"]["high"], mon >= t["monetary"]["mid"]],
            [3, 2],
            default=1,
        )

        out["R_score"] = r_score.astype(int)
        out["F_score"] = f_score.astype(int)
        out["M_score"] = m_score.astype(int)
        out["segment"] = [
            SEGMENT_MAP[(bool(r == 3), bool(f == 3), bool(m == 3))]
            for r, f, m in zip(r_score, f_score, m_score)
        ]
        return out[SEGMENT_COLUMNS]

    # ------------------------------------------------------ full pipeline
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        integrated = self.data_integration()
        extra_cols = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]

        if integrated.empty:
            result = integrated.copy()
            for col in extra_cols:
                result[col] = pd.Series(dtype=object)
            return result

        rfm_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        seg_cols = seg[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = integrated.merge(seg_cols, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])

        result["detail_link"] = [
            "repo://{}/detail?store_id={}&date={}".format(
                repo, sid, pd.Timestamp(d).strftime("%Y-%m-%d")
            )
            for repo, sid, d in zip(
                result["git_repo"], result["store_id"], result["trans_date"]
            )
        ]
        return result.reset_index(drop=True)
