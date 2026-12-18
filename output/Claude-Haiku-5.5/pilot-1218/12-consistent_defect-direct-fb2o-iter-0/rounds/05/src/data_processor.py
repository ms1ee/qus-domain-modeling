"""Data cleansing, feature engineering, RFM segmentation and pipeline orchestration."""

from datetime import datetime

import numpy as np
import pandas as pd


VALID_PRIVATE_DOMAIN_TYPES = ["Headquarters Direct", "Regional Focus"]
# §2.1 uses 'High'; the overview defines high-value stores as 'High Value'.
HIGH_VALUE_TYPES = ["High", "High Value"]

# Configurable RFM industry thresholds
RECENCY_WEEKS_HIGH = 8      # recency (weeks) <= 8 -> score 3
RECENCY_WEEKS_MID = 26      # recency (weeks) <= 26 -> score 2, else 1
FREQUENCY_HIGH = 1.0        # average monthly transactions >= 1.0 -> score 3
FREQUENCY_MID = 0.5         # average monthly transactions >= 0.5 -> score 2, else 1
MONETARY_HIGH = 3000.0      # average monthly amount >= 3000 -> score 3
MONETARY_MID = 1000.0       # average monthly amount >= 1000 -> score 2, else 1

# (R high, F high, M high) -> segment name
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


def _normalize_text(series):
    """Trim surrounding whitespace and lower-case a string Series for matching."""
    return series.astype("string").str.strip().str.lower()


class DataProcessor:
    """Processes the loaded store, sales and warehouse tables."""

    def __init__(self):
        self.store_df = None
        self.sales_df = None
        self.warehouse_df = None

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self.store_df = store_df.copy() if store_df is not None else None
        self.sales_df = sales_df.copy() if sales_df is not None else None
        self.warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    # ------------------------------------------------------- multi-table join
    def data_integration(self):
        """
        Multi-table join: link the store dimension and sales detail via
        store_key, then link sales with warehouse information via biz_id.
        Returns the joined rows with all of their columns.
        """
        if self.store_df is None or self.sales_df is None or self.warehouse_df is None:
            raise ValueError("No data loaded. Call load_data() first.")

        stores = self.store_df.copy()
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

        sales = self.sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        # Join store dimension and sales via store_key
        df = sales.merge(stores, on="store_key", how="inner")

        # Join sales with warehouse information via biz_id
        warehouse = self.warehouse_df[["biz_id", "git_repo"]].drop_duplicates("biz_id")
        df = df.merge(warehouse, on="biz_id", how="inner")

        return df.reset_index(drop=True)

    # ------------------------------------------- conditional filter (§2.1)
    def _conditional_filter(self, df):
        """
        Retain only stores with a high-value type and a valid private domain
        type (normalised, case-insensitive text comparison).
        """
        if df is None or df.empty:
            return df
        value_norm = _normalize_text(df["a_value_type"])
        domain_norm = _normalize_text(df["private_domain_type"])
        high_norm = [t.lower() for t in HIGH_VALUE_TYPES]
        domain_valid_norm = [d.lower() for d in VALID_PRIVATE_DOMAIN_TYPES]
        mask = (
            value_norm.isin(high_norm).fillna(False).to_numpy(dtype=bool)
            & domain_norm.isin(domain_valid_norm).fillna(False).to_numpy(dtype=bool)
        )
        return df[mask].reset_index(drop=True)

    # --------------------------------------------------- cleansing (§2.2)
    def _cleanse(self, df):
        """
        Missing value handling, outlier filtering and deduplication on the
        joined data.
        """
        if df is None or df.empty:
            return df

        data = df.copy()
        # Missing value handling: brand name
        data["brand_name"] = data["brand_name"].replace("", np.nan)
        data["brand_name"] = data["brand_name"].fillna("Unknown Brand")

        # Missing value handling: NULL amount / trans_date
        data = data.dropna(subset=["amount", "trans_date"])

        # Outlier filtering: non-positive amounts and transactions before opening
        data = data[(data["amount"] > 0) & (data["trans_date"] >= data["opening_date"])]

        # Deduplication on composite key, keeping the latest record
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")

        data = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return data.reset_index(drop=True)

    # ----------------------------------------------------------------- RFM
    def calculate_rfm_metrics(self, df):
        """
        df columns: store_id, trans_date, amount.
        Returns one row per store: store_id, recency, frequency, monetary.
        """
        columns = RFM_COLUMNS
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        now = datetime.now()
        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")

        grouped = data.groupby("store_id").agg(
            last_date=("trans_date", "max"),
            first_date=("trans_date", "min"),
            n_trans=("amount", "size"),
            total_amount=("amount", "sum"),
        ).reset_index()

        grouped["recency"] = (now - grouped["last_date"]).dt.days
        grouped["months"] = np.maximum(
            (grouped["last_date"] - grouped["first_date"]).dt.days / 30.0, 1.0
        )
        grouped["frequency"] = grouped["n_trans"] / grouped["months"]
        grouped["monetary"] = grouped["total_amount"] / grouped["months"]

        return grouped[columns].reset_index(drop=True)

    # ------------------------------------------------- time series decomposition
    def time_series_decomposition(self, df):
        """
        df columns: store_id, trans_date, amount.
        Builds each store's monthly amount series and applies an STL-style
        decomposition (LOESS-like moving-average trend, seasonal averaging,
        residual). Returns one row per store with the latest trend, seasonal
        and residual values.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data["month"] = data["trans_date"].dt.to_period("M")

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = grp.groupby("month")["amount"].sum()
            idx = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M")
            y = monthly.reindex(idx, fill_value=0.0).to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_like(y)
            rows.append({
                "store_id": store_id,
                "trend": float(trend[-1]),
                "seasonal": float(seasonal[-1]),
                "residual": float(residual[-1]),
            })

        return pd.DataFrame(rows, columns=columns)

    @staticmethod
    def _stl_like(y, period=12):
        """
        Lightweight STL-style decomposition using only numpy/pandas.
        Trend: centered moving average (LOESS-like smoother).
        Seasonal: mean detrended value per position in the cycle, centred.
        Residual: y - trend - seasonal.
        """
        n = len(y)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty
        if n < 4:
            trend = np.full(n, float(np.mean(y)))
            seasonal = np.zeros(n)
        elif n < 2 * period:
            window = max(2, n // 4)
            trend = pd.Series(y).rolling(window=window, center=True, min_periods=1).mean().to_numpy()
            seasonal = np.zeros(n)
        else:
            trend = pd.Series(y).rolling(window=period, center=True, min_periods=1).mean().to_numpy()
            detrended = y - trend
            pattern = np.array([detrended[k::period].mean() for k in range(period)])
            pattern = pattern - pattern.mean()
            seasonal = pattern[np.arange(n) % period]
        residual = y - trend - seasonal
        return trend, seasonal, residual

    # ------------------------------------------------------------- value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """
        Combine RFM monetary value and STL trend component to produce value_tag.
        Returns one row per store: store_id, value_tag.
        """
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=["store_id", "value_tag"])

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]] if decomp_df is not None and not decomp_df.empty
            else pd.DataFrame({"store_id": [], "trend": []}),
            on="store_id",
            how="left",
        )
        monetary = pd.to_numeric(merged["monetary"], errors="coerce")
        trend = pd.to_numeric(merged["trend"], errors="coerce")
        ratio = trend / monetary.where(monetary > 0)

        tags = np.select(
            [ratio >= 1.05, ratio >= 0.95],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------- segmentation
    def rfm_segmentation(self, rfm_df):
        """
        Adds R_score, F_score, M_score (1-3, 3 = best tier) and segment.
        A dimension counts as high only at score 3.
        """
        out = rfm_df.copy()
        if out.empty:
            for col in ["R_score", "F_score", "M_score"]:
                out[col] = pd.Series(dtype=int)
            out["segment"] = pd.Series(dtype=object)
            return out

        weeks = pd.to_numeric(out["recency"], errors="coerce").astype(float) / 7.0
        freq = pd.to_numeric(out["frequency"], errors="coerce").astype(float)
        mon = pd.to_numeric(out["monetary"], errors="coerce").astype(float)

        out["R_score"] = np.select(
            [weeks <= RECENCY_WEEKS_HIGH, weeks <= RECENCY_WEEKS_MID], [3, 2], default=1
        ).astype(int)
        out["F_score"] = np.select(
            [freq >= FREQUENCY_HIGH, freq >= FREQUENCY_MID], [3, 2], default=1
        ).astype(int)
        out["M_score"] = np.select(
            [mon >= MONETARY_HIGH, mon >= MONETARY_MID], [3, 2], default=1
        ).astype(int)

        keys = zip(
            (out["R_score"] == 3).tolist(),
            (out["F_score"] == 3).tolist(),
            (out["M_score"] == 3).tolist(),
        )
        out["segment"] = [SEGMENT_MAP[(bool(r), bool(f), bool(m))] for r, f, m in keys]
        return out

    @staticmethod
    def segment_statistics(df):
        """
        Store count proportion and transaction amount contribution per segment.
        """
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        stores_per_seg = df.groupby("segment")["store_id"].nunique()
        amount_per_seg = df.groupby("segment")["amount"].sum()

        out = pd.DataFrame({
            "store_count": stores_per_seg,
            "store_ratio": stores_per_seg / total_stores if total_stores else 0.0,
            "amount_total": amount_per_seg,
            "amount_ratio": amount_per_seg / total_amount if total_amount else 0.0,
        }).reset_index()
        out = out.rename(columns={out.columns[0]: "segment"})
        return out.sort_values("store_count", ascending=False).reset_index(drop=True)

    # ----------------------------------------------------------------- pipeline
    def process_all(self):
        """
        Whole pipeline on the loaded data; one row per transaction.
        """
        joined = self.data_integration()
        filtered = self._conditional_filter(joined)
        df = self._cleanse(filtered)
        extra_columns = ["recency", "frequency", "monetary", "segment", "value_tag", "detail_link"]
        if df.empty:
            return pd.DataFrame(columns=list(df.columns) + extra_columns)

        txn = df[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(txn)
        decomp = self.time_series_decomposition(txn)
        seg = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        result = df.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://" + result["git_repo"].astype(str)
            + "/detail?store_id=" + result["store_id"].astype(str)
            + "&date=" + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result.reset_index(drop=True)
