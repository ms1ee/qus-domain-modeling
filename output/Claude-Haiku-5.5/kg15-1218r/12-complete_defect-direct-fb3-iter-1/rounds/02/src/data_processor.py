"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime
from urllib.parse import urlencode

import numpy as np
import pandas as pd


class DataProcessor:
    """Runs the end-to-end analytics pipeline on loaded store, sales and warehouse tables."""

    HIGH_VALUE_TYPE = "High Value"
    UNKNOWN_BRAND = "Unknown Brand"
    DETAIL_BASE_URL = "https://retail-ops.example.com/store-detail"

    STL_PERIOD = 12
    STABLE_RECENCY_DAYS = 90
    GROWTH_RATIO = 1.1
    STABLE_RATIO = 0.9

    # Configurable industry thresholds. Score 3 = high tier, 2 = medium, 1 = low.
    # Recency is in days (lower is better); frequency is transactions per month
    # and monetary is average monthly amount (higher is better).
    DEFAULT_RFM_THRESHOLDS = {
        "recency": {"high": 60, "medium": 180},
        "frequency": {"high": 1.0, "medium": 0.5},
        "monetary": {"high": 2000.0, "medium": 800.0},
    }

    # Keys are (R_high, F_high, M_high) where 1 means the dimension scored 3.
    SEGMENT_NAMES = {
        (1, 1, 1): "High-Value Customer",
        (0, 1, 1): "Important Retention Customer",
        (1, 0, 1): "Important Development Customer",
        (0, 0, 1): "Important Recovery Customer",
        (1, 1, 0): "General Value Customer",
        (0, 1, 0): "General Retained Customer",
        (1, 0, 0): "General Development Customer",
        (0, 0, 0): "General New Customer",
    }
    SEGMENT_TYPES = [
        "High-Value Customer",
        "Important Retention Customer",
        "Important Development Customer",
        "Important Recovery Customer",
        "General Value Customer",
        "General Retained Customer",
        "General Development Customer",
        "General New Customer",
    ]

    PROCESSED_EXTRA_COLUMNS = [
        "recency",
        "frequency",
        "monetary",
        "segment",
        "value_tag",
        "detail_link",
    ]

    def __init__(self, rfm_thresholds=None):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None
        self.processed_df = None
        self.rfm_thresholds = rfm_thresholds or self.DEFAULT_RFM_THRESHOLDS

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join store, sales and warehouse tables and keep only High Value stores."""
        self._require_loaded()
        stores = self.store_df.copy()
        stores["store_key"] = pd.to_numeric(stores["store_key"], errors="coerce").astype("Int64")
        stores = stores[stores["a_value_type"] == self.HIGH_VALUE_TYPE]

        sales = self.sales_df.copy()
        if "store_id" in sales.columns:
            sales = sales.drop(columns=["store_id"])
        sales["store_key"] = pd.to_numeric(sales["store_key"], errors="coerce").astype("Int64")

        joined = stores.merge(sales, on="store_key", how="inner")
        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        joined = joined.merge(warehouse, on="biz_id", how="left")
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Cleansing and deduplication
    # ------------------------------------------------------------------ #
    def clean_data(self, df):
        """Fill missing brands, drop NULL amounts, remove outliers and deduplicate."""
        out = df.copy()
        if "brand_name" not in out.columns:
            out["brand_name"] = None
        out["brand_name"] = out["brand_name"].replace("", np.nan)
        out["brand_name"] = out["brand_name"].fillna(self.UNKNOWN_BRAND)

        if "amount" in out.columns:
            out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
        else:
            out["amount"] = np.nan
        out["trans_date"] = pd.to_datetime(out["trans_date"], errors="coerce")

        mask = out["amount"].notna() & out["trans_date"].notna() & (out["amount"] > 0)
        if "opening_date" in out.columns:
            out["opening_date"] = pd.to_datetime(out["opening_date"], errors="coerce")
            mask = mask & (out["opening_date"].isna() | (out["trans_date"] >= out["opening_date"]))
        out = out.loc[mask].copy()

        # Keep the latest record (first row after sorting trans_date descending)
        # for each composite key biz_id + trans_date + store_id.
        out = out.sort_values("trans_date", ascending=False, kind="mergesort")
        dedup_keys = [c for c in ["biz_id", "trans_date", "store_id"] if c in out.columns]
        if dedup_keys:
            out = out.drop_duplicates(subset=dedup_keys, keep="first")
        out = out.sort_values("trans_date", kind="mergesort").reset_index(drop=True)
        return out

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """One row per store: store_id, recency, frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        grouped = (
            data.groupby("store_id")
            .agg(
                last_date=("trans_date", "max"),
                first_date=("trans_date", "min"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )

        now = pd.Timestamp(datetime.now())
        recency = (now - grouped["last_date"]).dt.days.clip(lower=0)
        months = ((grouped["last_date"] - grouped["first_date"]).dt.days / 30.0).clip(lower=1.0)
        frequency = grouped["tx_count"] / months
        monetary = grouped["total_amount"] / months

        return pd.DataFrame(
            {
                "store_id": grouped["store_id"],
                "recency": recency.astype(int),
                "frequency": frequency.astype(float),
                "monetary": monetary.astype(float),
            },
            columns=columns,
        )

    @staticmethod
    def _stl_decompose(y, period):
        """Simplified STL-style decomposition: trend (moving average), seasonal (period means), residual."""
        n = len(y)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty
        y = np.asarray(y, dtype=float)

        if n < 2 * period:
            trend = (
                pd.Series(y)
                .rolling(window=min(3, n), center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
            seasonal = np.zeros(n)
        else:
            seasonal = np.zeros(n)
            trend = np.zeros(n)
            positions = np.arange(n) % period
            for _ in range(2):
                deseasoned = y - seasonal
                trend = (
                    pd.Series(deseasoned)
                    .rolling(window=period, center=True, min_periods=1)
                    .mean()
                    .to_numpy()
                )
                detrended = y - trend
                means = pd.Series(detrended).groupby(positions).mean()
                means = means - means.mean()
                seasonal = means.reindex(positions).to_numpy()

        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """One row per store: store_id, trend, seasonal, residual (latest values of STL components)."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        rows = []
        for store_id, group in data.groupby("store_id"):
            index = pd.DatetimeIndex(pd.to_datetime(group["trans_date"]).to_numpy())
            series = pd.Series(group["amount"].astype(float).to_numpy(), index=index)
            monthly = series.resample("MS").sum()
            y = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(y, self.STL_PERIOD)
            if len(y) == 0:
                t_val = s_val = r_val = 0.0
            else:
                t_val = float(trend[-1])
                s_val = float(seasonal[-1])
                r_val = float(residual[-1])
            rows.append(
                {
                    "store_id": store_id,
                    "trend": t_val,
                    "seasonal": s_val,
                    "residual": r_val,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def generate_value_tags(self, rfm_df, decomp_df):
        """One row per store: store_id, value_tag."""
        if rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        base = rfm_df[["store_id", "recency", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="left"
        )
        monetary = base["monetary"].astype(float).where(lambda s: s > 0)
        trend = base["trend"].astype(float)
        ratio = trend / monetary
        recency = base["recency"].astype(float)

        growth = (ratio >= self.GROWTH_RATIO).to_numpy()
        stable = (
            (ratio >= self.STABLE_RATIO)
            & (ratio < self.GROWTH_RATIO)
            & (recency <= self.STABLE_RECENCY_DAYS)
        ).to_numpy()
        tags = np.select(
            [growth, stable],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": base["store_id"].to_numpy(), "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    @staticmethod
    def _tier(values, high, medium, higher_is_better=True):
        v = np.asarray(values, dtype=float)
        if higher_is_better:
            high_mask = v >= high
            medium_mask = v >= medium
        else:
            high_mask = v <= high
            medium_mask = v <= medium
        return np.where(high_mask, 3, np.where(medium_mask, 2, 1)).astype(int)

    def rfm_segmentation(self, rfm_df):
        """Adds R_score, F_score, M_score (1-3, 3 = best) and segment."""
        out = rfm_df.copy()
        th = self.rfm_thresholds

        r_score = self._tier(
            out["recency"].to_numpy(dtype=float),
            th["recency"]["high"],
            th["recency"]["medium"],
            higher_is_better=False,
        )
        f_score = self._tier(
            out["frequency"].to_numpy(dtype=float),
            th["frequency"]["high"],
            th["frequency"]["medium"],
        )
        m_score = self._tier(
            out["monetary"].to_numpy(dtype=float),
            th["monetary"]["high"],
            th["monetary"]["medium"],
        )

        out["R_score"] = r_score
        out["F_score"] = f_score
        out["M_score"] = m_score

        keys = zip(
            (r_score == 3).astype(int),
            (f_score == 3).astype(int),
            (m_score == 3).astype(int),
        )
        segments = [self.SEGMENT_NAMES[(int(r), int(f), int(m))] for r, f, m in keys]
        out["segment"] = pd.Series(segments, index=out.index, dtype=object)
        return out

    def segment_statistics(self, df):
        """Store count and transaction amount proportions for each segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if df is None or df.empty:
            return pd.DataFrame(
                [{"segment": s, "store_count": 0, "store_ratio": 0.0, "amount_total": 0.0, "amount_ratio": 0.0}
                 for s in self.SEGMENT_TYPES],
                columns=columns,
            )

        stores = df[["store_id", "segment"]].drop_duplicates(subset=["store_id"])
        total_stores = len(stores)
        store_counts = stores.groupby("segment").size().reindex(self.SEGMENT_TYPES, fill_value=0)

        amounts = df.groupby("segment")["amount"].sum().reindex(self.SEGMENT_TYPES, fill_value=0.0)
        total_amount = float(df["amount"].sum())

        rows = []
        for seg in self.SEGMENT_TYPES:
            count = int(store_counts.loc[seg])
            amt = float(amounts.loc[seg])
            rows.append(
                {
                    "segment": seg,
                    "store_count": count,
                    "store_ratio": round(count / total_stores * 100, 2) if total_stores else 0.0,
                    "amount_total": round(amt, 2),
                    "amount_ratio": round(amt / total_amount * 100, 2) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------------ #
    # Detail link
    # ------------------------------------------------------------------ #
    def build_detail_link(self, store_id, biz_id, trans_date):
        """Build a copyable detail-page link with store, business group and date parameters."""
        params = urlencode(
            [
                ("store_id", str(store_id)),
                ("biz_id", str(biz_id)),
                ("trans_date", "{:%Y-%m-%d}".format(pd.Timestamp(trans_date))),
            ]
        )
        return "{}?{}".format(self.DETAIL_BASE_URL, params)

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        joined = self.data_integration()
        cleaned = self.clean_data(joined)

        metrics_input = cleaned[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metrics_input)
        decomp = self.time_series_decomposition(metrics_input)
        rfm_seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        result = cleaned.merge(
            rfm_seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")

        links = [
            self.build_detail_link(sid, bid, d)
            for sid, bid, d in zip(result["store_id"], result["biz_id"], result["trans_date"])
        ]
        result["detail_link"] = pd.Series(links, index=result.index, dtype=object)
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result = result.reset_index(drop=True)
        self.processed_df = result
        return result
