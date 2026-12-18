"""Data integration, cleansing, RFM analytics, STL decomposition and segmentation."""

from datetime import datetime

import numpy as np
import pandas as pd


PERIOD = 12  # monthly seasonality for STL


def _loess_1d(x_train, y_train, x_eval, q):
    """Local linear regression (LOESS) with tricube weights using q nearest points."""
    x_train = np.asarray(x_train, dtype=float)
    y_train = np.asarray(y_train, dtype=float)
    x_eval = np.asarray(x_eval, dtype=float)
    n = len(x_train)
    q = int(min(max(q, 2), n))
    out = np.empty(len(x_eval), dtype=float)
    for i, x0 in enumerate(x_eval):
        d = np.abs(x_train - x0)
        idx = np.argsort(d, kind="stable")[:q]
        dq = d[idx]
        h = dq.max()
        if h <= 0:
            h = 1.0
        w = np.clip(1.0 - (dq / h) ** 3, 0.0, None) ** 3
        xs = x_train[idx]
        ys = y_train[idx]
        sw = w.sum()
        if sw <= 0:
            out[i] = ys.mean()
            continue
        mx = np.dot(w, xs) / sw
        my = np.dot(w, ys) / sw
        sxx = np.dot(w, (xs - mx) ** 2)
        if sxx < 1e-12:
            out[i] = my
        else:
            slope = np.dot(w, (xs - mx) * (ys - my)) / sxx
            out[i] = my + slope * (x0 - mx)
    return out


def _moving_average(a, window):
    return np.convolve(a, np.ones(window) / window, mode="valid")


def _stl_decompose(y, period, seasonal_span=7, inner_iter=2):
    """Simplified STL decomposition (inner loop only). Returns trend, seasonal, residual."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    p = period
    trend_span = int(np.ceil(1.5 * p / (1 - 1.5 / seasonal_span)))
    if trend_span % 2 == 0:
        trend_span += 1
    low_span = p if p % 2 == 1 else p + 1
    x = np.arange(n, dtype=float)

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner_iter):
        detrended = y - trend
        ext = np.zeros(n + 2 * p)
        # Step 1: smooth each cycle-subseries, extended by one point on each side.
        for k in range(p):
            idx = np.arange(k, n, p)
            m = len(idx)
            if m == 0:
                continue
            sub_x = np.arange(m, dtype=float)
            eval_x = np.arange(-1, m + 1, dtype=float)
            sm = _loess_1d(sub_x, detrended[idx], eval_x, seasonal_span)
            ext[k + p * np.arange(m + 2)] = sm
        # Step 2: low-pass filter of the smoothed cycle-subseries.
        c = _moving_average(ext, p)
        c = _moving_average(c, p)
        c = _moving_average(c, 3)
        low = _loess_1d(x, c, x, low_span)
        # Step 3: deseasonalize and smooth the trend.
        seasonal = ext[p : p + n] - low
        deseasonalized = y - seasonal
        trend = _loess_1d(x, deseasonalized, x, trend_span)

    residual = y - trend - seasonal
    return trend, seasonal, residual


class DataProcessor:
    """End-to-end analytics pipeline for high-value store operations."""

    HIGH_VALUE_TYPE = "High Value"
    ALLOWED_DOMAINS = ("Headquarters Direct", "Regional Focus")
    DEFAULT_BRAND = "Unknown Brand"

    # Configurable RFM thresholds.
    # recency: days since last transaction (lower is better) -> score 3 if <= high, 2 if <= mid
    # frequency: average monthly transactions -> score 3 if >= high, 2 if >= mid
    # monetary: average monthly transaction amount -> score 3 if >= high, 2 if >= mid
    RFM_THRESHOLDS = {
        "recency": {"high": 30, "mid": 90},
        "frequency": {"high": 0.5, "mid": 0.25},
        "monetary": {"high": 1000.0, "mid": 500.0},
    }

    # Key: (R is high, F is high, M is high). A dimension counts as high only at score 3.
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

    PROCESS_COLUMNS = [
        "store_key",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "a_value_type",
        "opening_date",
        "sales_id",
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

    # ------------------------------------------------------------------ loading
    def load_data(self, store_df, sales_df, warehouse_df):
        self._store_df = store_df.copy() if store_df is not None else None
        self._sales_df = sales_df.copy() if sales_df is not None else None
        self._warehouse_df = warehouse_df.copy() if warehouse_df is not None else None

    def _check_loaded(self):
        if self._store_df is None or self._sales_df is None or self._warehouse_df is None:
            raise RuntimeError("Data not loaded. Call load_data() first.")

    @classmethod
    def _fill_brand(cls, value):
        if isinstance(value, str) and value.strip():
            return value
        return cls.DEFAULT_BRAND

    # ------------------------------------------------------ integration + cleanse
    def data_integration(self):
        """Join, filter, cleanse and deduplicate the loaded tables."""
        self._check_loaded()

        stores = self._store_df.copy()
        stores["brand_name"] = stores["brand_name"].apply(self._fill_brand)
        stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")
        mask = (
            stores["a_value_type"].astype(str).str.strip() == self.HIGH_VALUE_TYPE
        ) & stores["private_domain_type"].isin(self.ALLOWED_DOMAINS)
        stores = stores[mask]

        sales = self._sales_df.copy()
        sales["trans_date"] = pd.to_datetime(sales["trans_date"], errors="coerce")
        sales["amount"] = pd.to_numeric(sales["amount"], errors="coerce")

        warehouse = self._warehouse_df[["biz_id", "git_repo"]].drop_duplicates("biz_id")

        # Multi-table join: store dimension <-> sales (store_key), sales <-> warehouse (biz_id).
        joined = sales.merge(stores, on="store_key", how="inner")
        joined = joined.merge(warehouse, on="biz_id", how="inner")

        # Missing values and outliers.
        joined = joined[joined["amount"].notna()]
        joined = joined[joined["amount"] > 0]
        joined = joined[joined["trans_date"].notna() & joined["opening_date"].notna()]
        joined = joined[joined["trans_date"] >= joined["opening_date"]]

        # Deduplication on (biz_id, trans_date, store_id), keeping the latest by trans_date.
        joined = (
            joined.sort_values("trans_date", ascending=False, kind="mergesort")
            .drop_duplicates(subset=["biz_id", "trans_date", "store_id"], keep="first")
            .sort_index()
        )
        return joined.reset_index(drop=True)

    # ------------------------------------------------------------ RFM metrics
    def calculate_rfm_metrics(self, df):
        """Return one row per store: store_id, recency, frequency, monetary."""
        columns = ["store_id", "recency", "frequency", "monetary"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])
        if d.empty:
            return pd.DataFrame(columns=columns)

        grp = (
            d.groupby("store_id")
            .agg(
                first_date=("trans_date", "min"),
                last_date=("trans_date", "max"),
                tx_count=("amount", "size"),
                total_amount=("amount", "sum"),
            )
            .reset_index()
        )
        months = ((grp["last_date"] - grp["first_date"]).dt.days / 30.0).clip(lower=1.0)
        recency = (pd.Timestamp(datetime.now()) - grp["last_date"]).dt.days.clip(lower=0)

        return pd.DataFrame(
            {
                "store_id": grp["store_id"].values,
                "recency": recency.astype(float).values,
                "frequency": (grp["tx_count"] / months).astype(float).values,
                "monetary": (grp["total_amount"] / months).astype(float).values,
            }
        )

    # --------------------------------------------------------- STL decomposition
    def time_series_decomposition(self, df):
        """Return one row per store: store_id, trend, seasonal, residual (latest values)."""
        columns = ["store_id", "trend", "seasonal", "residual"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        d = df[["store_id", "trans_date", "amount"]].copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"], errors="coerce")
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        d = d.dropna(subset=["trans_date", "amount"])

        rows = []
        for store_id, g in d.groupby("store_id"):
            monthly = (
                g.set_index("trans_date")["amount"].sort_index().resample("MS").mean()
            )
            if monthly.empty:
                continue
            monthly = monthly.interpolate(limit_direction="both")
            y = monthly.to_numpy(dtype=float)
            n = len(y)
            if n >= 2 * PERIOD:
                trend, seasonal, residual = _stl_decompose(y, PERIOD)
                t, s, r = trend[-1], seasonal[-1], residual[-1]
            elif n >= 2:
                # Too short for seasonal decomposition: linear trend fallback.
                x = np.arange(n, dtype=float)
                coef = np.polyfit(x, y, 1)
                fitted = np.polyval(coef, x)
                t, s = fitted[-1], 0.0
                r = y[-1] - t
            else:
                t, s, r = y[-1], 0.0, 0.0
            rows.append(
                {
                    "store_id": store_id,
                    "trend": float(t),
                    "seasonal": float(s),
                    "residual": float(r),
                }
            )
        return pd.DataFrame(rows, columns=columns)

    # ------------------------------------------------------------ value tags
    def generate_value_tags(self, rfm_df, decomp_df):
        """Return one row per store: store_id, value_tag."""
        columns = ["store_id", "value_tag"]
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(columns=columns)

        decomp = decomp_df[["store_id", "trend"]] if decomp_df is not None and not decomp_df.empty \
            else pd.DataFrame(columns=["store_id", "trend"])
        m = rfm_df[["store_id", "monetary"]].merge(decomp, on="store_id", how="left")
        base = m["monetary"].astype(float).replace(0, np.nan)
        ratio = m["trend"].astype(float) / base

        tags = np.select(
            [ratio > 1.05, (ratio >= 0.95) & (ratio <= 1.05)],
            ["Growth High Value", "Stable High Value"],
            default="Potential High Value",
        )
        return pd.DataFrame({"store_id": m["store_id"].values, "value_tag": tags})

    # ------------------------------------------------------------ segmentation
    def rfm_segmentation(self, rfm_df):
        """Add R_score, F_score, M_score (1-3) and segment columns."""
        if rfm_df is None or rfm_df.empty:
            return pd.DataFrame(
                columns=["store_id", "recency", "frequency", "monetary",
                         "R_score", "F_score", "M_score", "segment"]
            )
        out = rfm_df.copy().reset_index(drop=True)
        th = self.RFM_THRESHOLDS
        rec = out["recency"].astype(float)
        freq = out["frequency"].astype(float)
        mon = out["monetary"].astype(float)

        out["R_score"] = np.where(
            rec <= th["recency"]["high"], 3,
            np.where(rec <= th["recency"]["mid"], 2, 1),
        ).astype(int)
        out["F_score"] = np.where(
            freq >= th["frequency"]["high"], 3,
            np.where(freq >= th["frequency"]["mid"], 2, 1),
        ).astype(int)
        out["M_score"] = np.where(
            mon >= th["monetary"]["high"], 3,
            np.where(mon >= th["monetary"]["mid"], 2, 1),
        ).astype(int)

        r_high = (out["R_score"] == 3).tolist()
        f_high = (out["F_score"] == 3).tolist()
        m_high = (out["M_score"] == 3).tolist()
        out["segment"] = [
            self.SEGMENT_MAP[(bool(r), bool(f), bool(m))]
            for r, f, m in zip(r_high, f_high, m_high)
        ]
        return out

    # ---------------------------------------------------------- full pipeline
    def process_all(self):
        """Run the whole pipeline; one row per transaction."""
        data = self.data_integration()
        if data.empty:
            return pd.DataFrame(columns=self.PROCESS_COLUMNS)

        data["trans_date"] = pd.to_datetime(data["trans_date"])
        rfm_input = data[["store_id", "trans_date", "amount"]]
        rfm = self.calculate_rfm_metrics(rfm_input)
        decomp = self.time_series_decomposition(rfm_input)
        tags = self.generate_value_tags(rfm, decomp)
        seg = self.rfm_segmentation(rfm)

        result = data.merge(
            seg[["store_id", "recency", "frequency", "monetary", "segment"]],
            on="store_id",
            how="left",
        )
        result = result.merge(tags, on="store_id", how="left")
        result["trans_date"] = pd.to_datetime(result["trans_date"])
        result["detail_link"] = (
            "repo://"
            + result["git_repo"].astype(str)
            + "/detail?store_id="
            + result["store_id"].astype(str)
            + "&date="
            + result["trans_date"].dt.strftime("%Y-%m-%d")
        )
        return result[self.PROCESS_COLUMNS].reset_index(drop=True)
