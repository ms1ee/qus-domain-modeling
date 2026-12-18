"""Data integration, cleansing, feature engineering and RFM segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


HIGH_VALUE_TYPES = ("High", "High Value")
VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"
DEFAULT_REPO = "Unknown Repo"

# Configurable industry thresholds used for the 1/2/3 RFM scores (3 = best).
RFM_THRESHOLDS = {
    # Recency measured in weeks since last transaction: smaller is better.
    "recency_weeks": {"high_max": 4, "mid_max": 12},
    # Frequency: average monthly transactions, larger is better.
    "frequency": {"high_min": 4, "mid_min": 2},
    # Monetary: average monthly transaction amount, larger is better.
    "monetary": {"high_min": 1000, "mid_min": 300},
}

# Key: (R_high, F_high, M_high) where 1 means the dimension scored 3.
SEGMENT_MAP = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}

VALUE_TAG_GROWTH = "Growth High Value"
VALUE_TAG_STABLE = "Stable High Value"
VALUE_TAG_POTENTIAL = "Potential High Value"


class DataProcessor:
    """Runs the integration, cleansing, feature engineering and segmentation pipeline."""

    def __init__(self):
        self._store_df = None
        self._sales_df = None
        self._warehouse_df = None

    # ------------------------------------------------------------------ #
    # Loading and integration
    # ------------------------------------------------------------------ #
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy()
        self._sales_df = sales_df.copy()
        self._warehouse_df = warehouse_df.copy()

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("No data loaded. Call load_data() first.")

    def data_integration(self):
        """Join and filter the loaded tables, keeping all columns.

        - Store dimension: fills empty brand names and keeps only High Value
          stores with the required private domain types.
        - Store dimension joined with sales detail on store_key (inner).
        - Sales detail joined with warehouse information on biz_id (left), so
          no sales row is lost when a business group has no warehouse entry.
        """
        self._check_loaded()

        store = self._store_df.copy()
        brand = store["brand_name"]
        empty_brand = brand.isna() | (brand.astype(str).str.strip() == "")
        store["brand_name"] = brand.where(~empty_brand, DEFAULT_BRAND)
        store["opening_date"] = pd.to_datetime(store["opening_date"], errors="coerce")
        store = store[
            store["a_value_type"].astype(str).str.strip().isin(HIGH_VALUE_TYPES)
        ]
        store = store[store["private_domain_type"].isin(VALID_PRIVATE_DOMAIN_TYPES)]

        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        warehouse = self._warehouse_df.drop_duplicates(subset=["biz_id"])

        merged = store.merge(sales, on="store_key", how="inner")
        merged = merged.merge(warehouse, on="biz_id", how="left")
        merged["git_repo"] = merged["git_repo"].fillna(DEFAULT_REPO)
        merged = merged.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return merged.reset_index(drop=True)

    def _cleanse(self, df):
        """Remove NULL amounts, outliers and duplicates from integrated rows."""
        if df is None or df.empty:
            return df.reset_index(drop=True) if df is not None else pd.DataFrame()

        data = df.dropna(subset=["amount", "trans_date"])
        # Outliers: non-positive amounts and transactions before store opening.
        data = data[data["amount"] > 0]
        data = data[data["trans_date"] >= data["opening_date"]]
        # Deduplicate on biz_id + trans_date + store_id, keeping the latest record.
        data = data.sort_values("trans_date", ascending=False, kind="mergesort")
        data = data.drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        return data.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Feature engineering
    # ------------------------------------------------------------------ #
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        now = datetime.now()
        rows = []
        for store_id, grp in data.groupby("store_id"):
            last = grp["trans_date"].max()
            first = grp["trans_date"].min()
            recency = max((now - last.to_pydatetime()).days, 0)
            months = max((last - first).days / 30.0, 1.0)
            frequency = len(grp) / months
            monetary = float(grp["amount"].sum()) / months
            rows.append(
                {
                    "store_id": store_id,
                    "recency": int(recency),
                    "frequency": float(frequency),
                    "monetary": float(monetary),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def time_series_decomposition(self, df):
        """Return one row per store: store_id, trend, seasonal, residual.

        The store's monthly transaction amount totals are decomposed with an
        STL-style procedure (LOESS-like local smoothing for the trend, cycle
        subseries averaging for the seasonal part). The values reported are
        those of the most recent month.
        """
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        data = df[["store_id", "trans_date", "amount"]].copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
        data = data.dropna(subset=["trans_date", "amount"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        rows = []
        for store_id, grp in data.groupby("store_id"):
            monthly = (
                grp.set_index("trans_date")["amount"].sort_index().resample("MS").sum()
            )
            values = monthly.to_numpy(dtype=float)
            trend, seasonal, residual = self._stl_decompose(values)
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(trend[-1]),
                    "seasonal": float(seasonal[-1]),
                    "residual": float(residual[-1]),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    @staticmethod
    def _stl_decompose(values, period=12, inner_iter=2):
        """Simplified STL decomposition implemented with numpy and pandas."""
        values = np.asarray(values, dtype=float)
        n = len(values)
        if n == 0:
            empty = np.zeros(0)
            return empty, empty, empty
        if n < 4:
            trend = np.full(n, values.mean())
            seasonal = np.zeros(n)
            residual = values - trend
            return trend, seasonal, residual

        p = period if n >= 2 * period else max(2, n // 2)
        seasonal = np.zeros(n)
        trend = np.zeros(n)
        for _ in range(inner_iter):
            deseasoned = values - seasonal
            trend = (
                pd.Series(deseasoned)
                .rolling(window=p, center=True, min_periods=1)
                .mean()
                .to_numpy()
            )
            detrended = values - trend
            seasonal = np.zeros(n)
            for i in range(p):
                idx = np.arange(i, n, p)
                seasonal[idx] = detrended[idx].mean()
            seasonal = seasonal - seasonal.mean()
        residual = values - trend - seasonal
        return trend, seasonal, residual

    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store: store_id, value_tag."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or decomp_df is None or rfm_df.empty or decomp_df.empty:
            return pd.DataFrame(columns=columns)

        merged = rfm_df[["store_id", "monetary"]].merge(
            decomp_df[["store_id", "trend"]], on="store_id", how="inner"
        )
        if merged.empty:
            return pd.DataFrame(columns=columns)

        monetary = pd.to_numeric(merged["monetary"], errors="coerce").to_numpy(dtype=float)
        trend = pd.to_numeric(merged["trend"], errors="coerce").to_numpy(dtype=float)
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(monetary > 0, trend / monetary, 0.0)

        tags = np.select(
            [ratio >= 1.1, ratio >= 0.9],
            [VALUE_TAG_GROWTH, VALUE_TAG_STABLE],
            default=VALUE_TAG_POTENTIAL,
        )
        return pd.DataFrame({"store_id": merged["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------------ #
    # RFM segmentation
    # ------------------------------------------------------------------ #
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        result = rfm_df.copy()
        if result.empty:
            for col in ["R_score", "F_score", "M_score"]:
                result[col] = pd.Series(dtype=int)
            result["segment"] = pd.Series(dtype=object)
            return result

        recency_weeks = pd.to_numeric(result["recency"], errors="coerce").to_numpy(dtype=float) / 7.0
        frequency = pd.to_numeric(result["frequency"], errors="coerce").to_numpy(dtype=float)
        monetary = pd.to_numeric(result["monetary"], errors="coerce").to_numpy(dtype=float)

        r_t = RFM_THRESHOLDS["recency_weeks"]
        f_t = RFM_THRESHOLDS["frequency"]
        m_t = RFM_THRESHOLDS["monetary"]

        # Recency: fewer weeks since last transaction is better.
        r_score = np.where(
            recency_weeks <= r_t["high_max"],
            3,
            np.where(recency_weeks <= r_t["mid_max"], 2, 1),
        )
        f_score = np.where(
            frequency >= f_t["high_min"],
            3,
            np.where(frequency >= f_t["mid_min"], 2, 1),
        )
        m_score = np.where(
            monetary >= m_t["high_min"],
            3,
            np.where(monetary >= m_t["mid_min"], 2, 1),
        )

        result["R_score"] = r_score.astype(int)
        result["F_score"] = f_score.astype(int)
        result["M_score"] = m_score.astype(int)

        segments = []
        for r, f, m in zip(r_score, f_score, m_score):
            key = (int(r == 3), int(f == 3), int(m == 3))
            segments.append(SEGMENT_MAP[key])
        result["segment"] = segments
        return result

    # ------------------------------------------------------------------ #
    # Whole pipeline
    # ------------------------------------------------------------------ #
    def process_all(self):
        """Run the full pipeline; return one row per transaction."""
        integrated = self._cleanse(self.data_integration())
        metric_input = integrated[["store_id", "trans_date", "amount"]]

        rfm = self.calculate_rfm_metrics(metric_input)
        decomp = self.time_series_decomposition(metric_input)
        segmented = self.rfm_segmentation(rfm)
        tags = self.generate_value_tags(rfm, decomp)

        stores_info = segmented[["store_id", "recency", "frequency", "monetary", "segment"]]
        result = integrated.merge(stores_info, on="store_id", how="left")
        result = result.merge(tags, on="store_id", how="left")
        result["value_tag"] = result["value_tag"].fillna("Unclassified")

        result["trans_date"] = pd.to_datetime(result["trans_date"], errors="coerce")
        date_str = result["trans_date"].dt.strftime("%Y-%m-%d")
        result["detail_link"] = [
            f"repo://{repo}/detail?store_id={sid}&date={d}"
            for repo, sid, d in zip(result["git_repo"], result["store_id"], date_str)
        ]
        return result.reset_index(drop=True)
