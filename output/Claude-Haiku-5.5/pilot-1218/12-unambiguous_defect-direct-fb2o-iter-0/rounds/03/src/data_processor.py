"""Data integration, cleansing, feature engineering, RFM segmentation and pipeline."""

from datetime import datetime

import numpy as np
import pandas as pd


class DataProcessor:
    """Processes the simulated store, sales and warehouse tables."""

    HIGH_VALUE_TYPE = "High Value"
    # Relevant private domain types. None means no domain-type restriction is
    # applied (the PRD does not enumerate the relevant types); set a list to
    # restrict the high-value stores to those types.
    RELEVANT_PRIVATE_DOMAIN_TYPES = None
    DEFAULT_BRAND = "Unknown Brand"

    # Configurable RFM thresholds (score 3 = best tier).
    RECENCY_THRESHOLDS_DAYS = (30, 90)      # recency <=30 -> 3, <=90 -> 2, else 1
    FREQUENCY_THRESHOLDS = (1.0, 0.5)       # monthly transactions >=1.0 -> 3, >=0.5 -> 2
    MONETARY_THRESHOLDS = (1500.0, 500.0)   # monthly amount >=1500 -> 3, >=500 -> 2

    # Trend growth (relative per month) thresholds for value tags.
    TREND_THRESHOLD = 0.02

    # STL settings.
    STL_PERIOD = 12
    STL_SEASONAL_SPAN = 7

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
    PROCESSED_EXTRA_COLUMNS = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
    DETAIL_LINK_BASE = "https://git.warehouse.local"

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------
    # Loading and integration
    # ------------------------------------------------------------------
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy()
        self.sales_df = sales_df.copy()
        self.warehouse_df = warehouse_df.copy()

    def _require_loaded(self):
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("Data not loaded. Call load_data() first.")

    def _clean_stores(self):
        stores = self.store_df.copy()
        brand = stores["brand_name"]
        valid = brand.notna() & brand.astype(str).str.strip().ne("")
        stores["brand_name"] = brand.where(valid, self.DEFAULT_BRAND)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        return stores

    def _clean_sales(self):
        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")
        sales = sales.dropna(subset=["amount"])          # NULL amounts
        sales = sales[sales["amount"] > 0]               # non-positive amounts
        sales = sales.dropna(subset=["trans_date"])
        return sales

    def data_integration(self):
        """Join, clean, filter and deduplicate the loaded tables.

        Returns the joined rows (all columns) for high-value stores, restricted
        to the relevant private domain types when such a restriction is configured.
        """
        self._require_loaded()

        stores = self._clean_stores()
        store_mask = stores["a_value_type"] == self.HIGH_VALUE_TYPE
        if self.RELEVANT_PRIVATE_DOMAIN_TYPES is not None:
            store_mask &= stores["private_domain_type"].isin(self.RELEVANT_PRIVATE_DOMAIN_TYPES)
        stores = stores[store_mask]

        sales = self._clean_sales()

        joined = sales.merge(stores, on="store_key", how="inner")
        # Outlier: transactions before the store opening date.
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        warehouse = self.warehouse_df.drop_duplicates(subset=["biz_id"])
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        # Deduplication on composite key, keeping the latest record.
        joined = joined.sort_values("trans_date", ascending=False, kind="mergesort")
        joined = joined.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        joined = joined.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    def calculate_rfm_metrics(self, df):
        """Per-store RFM metrics.

        recency: days from the last transaction to datetime.now().
        frequency: average monthly transaction count.
        monetary: average monthly transaction amount.
        Month count = max((last - first).days / 30, 1).
        """
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=self.RFM_COLUMNS)

        now = pd.Timestamp(datetime.now())
        agg = (
            data.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                txn_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((agg["last_date"] - agg["first_date"]).dt.days / 30.0).clip(lower=1.0)

        result = pd.DataFrame(
            {
                "store_id": agg["store_id"],
                "recency": (now - agg["last_date"]).dt.days,
                "frequency": agg["txn_count"] / months,
                "monetary": agg["total_amount"] / months,
            }
        )
        return result.reset_index(drop=True)

    @staticmethod
    def _odd(value):
        value = int(round(value))
        return value if value % 2 == 1 else value + 1

    @staticmethod
    def _loess_1d(y, span):
        """Local linear LOESS smoother with tricube weights over index positions."""
        y = np.asarray(y, dtype=float)
        n = len(y)
        if n == 0:
            return y.copy()
        if n < 3:
            return np.full(n, y.mean())

        max_span = n if n % 2 == 1 else n - 1
        span = min(DataProcessor._odd(span), max_span)
        span = max(span, 3)
        half = span // 2
        x = np.arange(n, dtype=float)
        out = np.empty(n)

        for i in range(n):
            lo = min(max(i - half, 0), n - span)
            hi = lo + span
            xs = x[lo:hi]
            ys = y[lo:hi]
            d = np.abs(xs - i)
            dmax = d.max() + 1.0
            w = (1.0 - (d / dmax) ** 3) ** 3
            sw = w.sum()
            xm = (w * xs).sum() / sw
            ym = (w * ys).sum() / sw
            sxx = (w * (xs - xm) ** 2).sum()
            if sxx < 1e-12:
                out[i] = ym
            else:
                slope = (w * (xs - xm) * (ys - ym)).sum() / sxx
                out[i] = ym + slope * (i - xm)
        return out

    def _stl(self, values):
        """Simplified STL decomposition (inner loop only, pure numpy/pandas).

        Returns (trend, seasonal, residual) arrays of the same length as values.
        """
        y = np.asarray(values, dtype=float)
        n = len(y)
        period = self.STL_PERIOD

        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty

        if n < 2 * period:
            trend = self._loess_1d(y, self._odd(max(3, n // 2)))
            seasonal = np.zeros(n)
            residual = y - trend
            return trend, seasonal, residual

        ns = self.STL_SEASONAL_SPAN
        nt = self._odd(1.5 * period / (1 - 1.5 / ns))
        trend = np.zeros(n)
        seasonal = np.zeros(n)
        for _ in range(2):
            detrended = y - trend
            cycle = np.empty(n)
            for k in range(period):
                idx = np.arange(k, n, period)
                cycle[idx] = self._loess_1d(detrended[idx], ns)
            low = pd.Series(cycle).rolling(period, center=True, min_periods=1).mean().to_numpy()
            seasonal = cycle - low
            trend = self._loess_1d(y - seasonal, nt)
        residual = y - trend - seasonal
        return trend, seasonal, residual

    def time_series_decomposition(self, df):
        """STL decomposition of each store's monthly transaction amount.

        Output per store:
          trend:    relative monthly growth rate of the STL trend component
                    (linear slope divided by the mean trend level)
          seasonal: last seasonal component value
          residual: last residual component value
        """
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])

        records = []
        for store_id, grp in data.groupby("store_id"):
            monthly = (
                grp.set_index("trans_date")
                .sort_index()["amount"]
                .resample("MS")
                .sum()
            )
            values = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl(values)
            n = len(values)

            if n >= 2:
                slope = float(np.polyfit(np.arange(n), trend, 1)[0])
                level = float(np.mean(trend))
                growth = slope / level if abs(level) > 1e-9 else 0.0
            else:
                growth = 0.0

            records.append(
                {
                    "store_id": store_id,
                    "trend": float(growth),
                    "seasonal": float(seasonal[-1]) if n else 0.0,
                    "residual": float(residual[-1]) if n else 0.0,
                }
            )

        return pd.DataFrame(records, columns=["store_id", "trend", "seasonal", "residual"])

    def generate_value_tags(self, rfm_df, decomp_df):
        """Combine RFM monetary value and STL trend into value_tag per store."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        rfm = rfm_df[["store_id", "monetary"]].copy()
        if decomp_df is not None and not decomp_df.empty:
            trend = decomp_df[["store_id", "trend"]]
        else:
            trend = pd.DataFrame(columns=["store_id", "trend"])
        merged = rfm.merge(trend, on="store_id", how="left")
        merged["trend"] = merged["trend"].fillna(0.0)

        median_monetary = merged["monetary"].median()
        growth = merged["trend"] > self.TREND_THRESHOLD
        stable = (merged["trend"].abs() <= self.TREND_THRESHOLD) & (
            merged["monetary"] >= median_monetary
        )
        merged["value_tag"] = np.select(
            [growth.to_numpy(), stable.to_numpy()],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return merged[["store_id", "value_tag"]].reset_index(drop=True)

    def rfm_segmentation(self, rfm_df):
        """Score R/F/M into tiers 1-3 (3 = best) and assign one of 8 segments."""
        result = rfm_df.copy()
        if result.empty:
            for col in ["R_score", "F_score", "M_score"]:
                result[col] = pd.Series(dtype=int)
            result["segment"] = pd.Series(dtype=object)
            return result

        rec = result["recency"].to_numpy(dtype=float)
        freq = result["frequency"].to_numpy(dtype=float)
        mon = result["monetary"].to_numpy(dtype=float)

        r1, r2 = self.RECENCY_THRESHOLDS_DAYS
        f1, f2 = self.FREQUENCY_THRESHOLDS
        m1, m2 = self.MONETARY_THRESHOLDS

        result["R_score"] = np.select([rec <= r1, rec <= r2], [3, 2], default=1)
        result["F_score"] = np.select([freq >= f1, freq >= f2], [3, 2], default=1)
        result["M_score"] = np.select([mon >= m1, mon >= m2], [3, 2], default=1)

        r_hi = (result["R_score"] == 3).tolist()
        f_hi = (result["F_score"] == 3).tolist()
        m_hi = (result["M_score"] == 3).tolist()
        result["segment"] = [
            self.SEGMENT_MAP[(bool(r), bool(f), bool(m))]
            for r, f, m in zip(r_hi, f_hi, m_hi)
        ]
        return result.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Whole pipeline
    # ------------------------------------------------------------------
    @classmethod
    def _build_detail_links(cls, df):
        """Detail link referring to the warehouse, the store and the transaction date.

        Format:
          https://git.warehouse.local/<git_repo>/stores/<store_id>/<YYYY-MM-DD>?store_key=<store_key>
        """
        dates = pd.to_datetime(df["trans_date"]).dt.strftime("%Y-%m-%d")
        return (
            cls.DETAIL_LINK_BASE
            + "/"
            + df["git_repo"].astype(str).str.strip()
            + "/stores/"
            + df["store_id"].astype(str).str.strip()
            + "/"
            + dates
            + "?store_key="
            + df["store_key"].astype(str).str.strip()
        )

    def process_all(self):
        """Run the full pipeline; returns one row per transaction."""
        self._require_loaded()
        integrated = self.data_integration()

        if integrated.empty:
            return pd.DataFrame(columns=list(integrated.columns) + self.PROCESSED_EXTRA_COLUMNS)

        metric_input = integrated[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        segmented = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        result = integrated.merge(
            segmented[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = self._build_detail_links(result)
        return result.reset_index(drop=True)
