"""Command-line tabular display, drill-down links and interactive filtering."""

import pandas as pd

from data_processor import DataProcessor, SEGMENT_NAMES


DISPLAY_SOURCE_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "monetary",
    "value_tag",
    "detail_link",
]

DISPLAY_HEADERS = {
    "biz_id": "Biz ID",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

REQUIRED_PROCESSED_COLUMNS = DISPLAY_SOURCE_COLUMNS + ["amount"]


class DataDisplay:
    """Holds processed data and renders filtered tables for the command line."""

    def __init__(self):
        self._data = None

    # ----------------------------------------------------------- loading
    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in REQUIRED_PROCESSED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)

    def has_data(self):
        return self._data is not None

    def _ensure_loaded(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    # --------------------------------------------------------- filtering
    @staticmethod
    def _parse_date(value):
        if value is None or value == "":
            return None
        try:
            return pd.Timestamp(value).normalize()
        except (ValueError, TypeError) as exc:
            raise ValueError(f"invalid date: {value!r}") from exc

    def available_segments(self):
        self._ensure_loaded()
        return [s for s in SEGMENT_NAMES if s in set(self._data["segment"].dropna())]

    def filter_data(self, segment_type=None, start_date=None, end_date=None):
        """Return processed rows filtered by segment type and/or date range (inclusive)."""
        self._ensure_loaded()
        data = self._data

        if segment_type:
            wanted = segment_type.strip().lower()
            data = data[data["segment"].astype(str).str.lower() == wanted]

        start = self._parse_date(start_date)
        end = self._parse_date(end_date)
        if start is not None:
            data = data[data["trans_date"] >= start]
        if end is not None:
            data = data[data["trans_date"] < end + pd.Timedelta(days=1)]
        return data.copy()

    # ------------------------------------------------------------- tables
    def build_table(self, segment_type=None, start_date=None, end_date=None):
        """Build the display table: rows by biz_id and trans_date, detail link last."""
        data = self.filter_data(segment_type, start_date, end_date)
        table = data[DISPLAY_SOURCE_COLUMNS].copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns=DISPLAY_HEADERS)
        return table.reset_index(drop=True)

    def render_table(self, table):
        if table is None or table.empty:
            return "No matching records."
        with pd.option_context(
            "display.max_colwidth", None, "display.width", 300, "display.max_columns", None
        ):
            return table.to_string(index=False)

    def show(self, segment_type=None, start_date=None, end_date=None):
        """Print the filtered table to standard output."""
        table = self.build_table(segment_type, start_date, end_date)
        print(self.render_table(table))
        print(f"\nRows: {len(table)}")
        return table

    # ------------------------------------------------------- statistics
    def segment_statistics(self):
        self._ensure_loaded()
        return DataProcessor().segment_statistics(self._data)

    def render_segment_statistics(self):
        stats = self.segment_statistics()
        display = stats.copy()
        display["store_count_proportion"] = (display["store_count_proportion"] * 100).round(2)
        display["amount_contribution_proportion"] = (
            display["amount_contribution_proportion"] * 100
        ).round(2)
        display["amount_total"] = display["amount_total"].round(2)
        display = display.rename(
            columns={
                "segment": "RFM Segment",
                "store_count": "Store Count",
                "store_count_proportion": "Store Share (%)",
                "amount_total": "Amount Total",
                "amount_contribution_proportion": "Amount Share (%)",
            }
        )
        return self.render_table(display)
