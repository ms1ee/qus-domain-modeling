"""Command-line tabular display and interactive query of processed store data."""

import pandas as pd

try:
    from src.data_processor import DataProcessor
except ImportError:  # executed from inside the src/ directory
    from data_processor import DataProcessor

TABLE_COLUMNS = [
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
    "org_path": "Org Structure",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

MENU_TEXT = """
==== High-Value Store Operations ====
1. Show all records
2. Filter by RFM segment type
3. Filter by transaction date range
4. Show segment statistics
5. Reset filters
0. Exit
"""


class DataDisplay:
    """Holds processed data, applies stackable filters and renders tables."""

    def __init__(self):
        self.processed_df = pd.DataFrame()
        self.filtered_df = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # ------------------------------------------------------------------
    # Loading and filtering
    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        data = pd.DataFrame() if df is None else df.copy()
        if not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(
                drop=True
            )
        self.processed_df = data
        self.reset_filters()

    def available_segments(self):
        if self.processed_df.empty or "segment" not in self.processed_df.columns:
            return []
        return sorted(self.processed_df["segment"].dropna().unique().tolist())

    def _apply_filters(self):
        data = self.processed_df.copy()
        if data.empty:
            self.filtered_df = data
            return self.filtered_df
        if self.segment_filter:
            data = data[data["segment"] == self.segment_filter]
        if self.start_date is not None:
            data = data[data["trans_date"] >= self.start_date]
        if self.end_date is not None:
            data = data[data["trans_date"] <= self.end_date]
        self.filtered_df = data.reset_index(drop=True)
        return self.filtered_df

    def filter_by_segment(self, segment):
        """Filter by segment type (case-insensitive). Empty value clears it."""
        if not segment or not str(segment).strip():
            self.segment_filter = None
        else:
            matches = [
                s for s in self.available_segments()
                if s.lower() == str(segment).strip().lower()
            ]
            if not matches:
                raise ValueError(f"Unknown segment type: {segment}")
            self.segment_filter = matches[0]
        return self._apply_filters()

    def filter_by_date_range(self, start=None, end=None):
        """Filter transactions between start and end (inclusive, YYYY-MM-DD)."""
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        self.start_date = start_ts
        self.end_date = end_ts
        return self._apply_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        self._apply_filters()

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def build_table(self, df=None):
        data = self.filtered_df if df is None else df
        table = data.reindex(columns=TABLE_COLUMNS).copy()
        if table.empty:
            return table.rename(columns=DISPLAY_HEADERS)
        table = table.sort_values(["biz_id", "trans_date"])
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        return table.rename(columns=DISPLAY_HEADERS).reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No matching store records."
        return table.to_string(index=False)

    def render_segment_statistics(self):
        stats = DataProcessor.segment_statistics(self.processed_df)
        if stats.empty:
            return "No segment statistics available."
        show = stats.copy()
        show["store_ratio"] = show["store_ratio"].map(lambda v: f"{v:.2%}")
        show["amount_total"] = show["amount_total"].round(2)
        show["amount_ratio"] = show["amount_ratio"].map(lambda v: f"{v:.2%}")
        return show.to_string(index=False)

    def _status_line(self):
        parts = [f"Records: {len(self.filtered_df)} / {len(self.processed_df)}"]
        if self.segment_filter:
            parts.append(f"segment={self.segment_filter}")
        if self.start_date is not None:
            parts.append(f"from={self.start_date:%Y-%m-%d}")
        if self.end_date is not None:
            parts.append(f"to={self.end_date:%Y-%m-%d}")
        return " | ".join(parts)

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def run_interactive(self, input_func=input, output_func=print):
        if self.processed_df.empty:
            output_func("No processed data available.")
            return

        while True:
            output_func(MENU_TEXT)
            try:
                choice = input_func("Select an option: ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            try:
                if choice == "0":
                    break
                elif choice == "1":
                    self.reset_filters()
                    output_func(self._status_line())
                    output_func(self.render_table())
                elif choice == "2":
                    output_func("Available segments: " + ", ".join(self.available_segments()))
                    segment = input_func("Segment name (blank to clear): ")
                    self.filter_by_segment(segment)
                    output_func(self._status_line())
                    output_func(self.render_table())
                elif choice == "3":
                    start = input_func("Start date YYYY-MM-DD (blank for none): ").strip()
                    end = input_func("End date YYYY-MM-DD (blank for none): ").strip()
                    self.filter_by_date_range(start or None, end or None)
                    output_func(self._status_line())
                    output_func(self.render_table())
                elif choice == "4":
                    output_func(self.render_segment_statistics())
                elif choice == "5":
                    self.reset_filters()
                    output_func(self._status_line())
                    output_func(self.render_table())
                else:
                    output_func("Invalid option, please try again.")
            except (ValueError, TypeError) as exc:
                output_func(f"Input error: {exc}")
