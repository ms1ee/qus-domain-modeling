"""Command-line display and interactive query of processed high-value store data."""

import pandas as pd

from data_processor import DataProcessor, SEGMENT_NAMES

DISPLAY_COLUMNS = [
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

COLUMN_HEADERS = {
    "biz_id": "Business Group",
    "trans_date": "Transaction Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

HELP_TEXT = """Commands:
  show                       show the current filtered table
  segments                   list available segment types
  segment <name>             filter by segment type (e.g. segment High-Value Customer)
  dates <start> <end>        filter by transaction date range (YYYY-MM-DD YYYY-MM-DD)
  stats                      show segment statistics for all loaded data
  reset                      clear all filters
  help                       show this help
  quit                       exit"""


class DataDisplay:
    """Holds processed data, applies filters and renders tables."""

    def __init__(self):
        self._data = pd.DataFrame(columns=DISPLAY_COLUMNS)
        self._source = pd.DataFrame()
        self._segment_filter = None
        self._date_range = None

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in DISPLAY_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data = data.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)

        self._source = data
        self._data = data[DISPLAY_COLUMNS].copy()
        self._segment_filter = None
        self._date_range = None

    def segment_names(self):
        return list(SEGMENT_NAMES)

    def filter_by_segment(self, segment):
        """Set (or clear with None) the segment filter and return filtered rows."""
        if segment is None:
            self._segment_filter = None
        else:
            matches = [s for s in SEGMENT_NAMES if s.lower() == str(segment).strip().lower()]
            if not matches:
                raise ValueError(f"Unknown segment type: {segment}")
            self._segment_filter = matches[0]
        return self.get_filtered_data()

    def filter_by_date_range(self, start, end):
        """Set the transaction date range filter (inclusive) and return filtered rows."""
        start_ts = pd.to_datetime(start, errors="coerce")
        end_ts = pd.to_datetime(end, errors="coerce")
        if pd.isna(start_ts) or pd.isna(end_ts):
            raise ValueError("Dates must be in YYYY-MM-DD format")
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        self._date_range = (start_ts, end_ts)
        return self.get_filtered_data()

    def reset_filters(self):
        self._segment_filter = None
        self._date_range = None
        return self.get_filtered_data()

    def get_filtered_data(self):
        data = self._data
        if self._segment_filter is not None:
            data = data[data["segment"] == self._segment_filter]
        if self._date_range is not None:
            start_ts, end_ts = self._date_range
            data = data[(data["trans_date"] >= start_ts) & (data["trans_date"] <= end_ts)]
        return data.reset_index(drop=True)

    def render_table(self, df=None):
        """Render rows as a text table with the Data Detail Link column at the end."""
        if df is None:
            df = self.get_filtered_data()
        if df.empty:
            return "No records match the current filters."
        table = df[DISPLAY_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].map(lambda v: f"{float(v):,.2f}")
        table = table.rename(columns=COLUMN_HEADERS)
        return table.to_string(index=False)

    def render_statistics(self):
        stats = DataProcessor.segment_statistics(self._source)
        view = stats.copy()
        view["store_count_proportion"] = view["store_count_proportion"].map(
            lambda v: f"{v * 100:.2f}%"
        )
        view["amount_total"] = view["amount_total"].map(lambda v: f"{v:,.2f}")
        view["amount_contribution_proportion"] = view["amount_contribution_proportion"].map(
            lambda v: f"{v * 100:.2f}%"
        )
        view = view.rename(
            columns={
                "segment": "RFM Segment",
                "store_count": "Store Count",
                "store_count_proportion": "Store Count Share",
                "amount_total": "Total Amount",
                "amount_contribution_proportion": "Amount Share",
            }
        )
        return view.to_string(index=False)

    def _status_line(self):
        seg = self._segment_filter if self._segment_filter else "All"
        if self._date_range:
            start_ts, end_ts = self._date_range
            dates = f"{start_ts:%Y-%m-%d} to {end_ts:%Y-%m-%d}"
        else:
            dates = "All"
        return f"Filters -> segment: {seg} | dates: {dates}"

    def show(self, output_func=print):
        df = self.get_filtered_data()
        output_func(self._status_line())
        output_func(f"Rows: {len(df)}")
        output_func(self.render_table(df))

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop. Results are re-rendered after every command."""
        output_func("Interactive query. Type 'help' for commands.")
        self.show(output_func)
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            line = (line or "").strip()
            if not line:
                continue
            lower = line.lower()
            try:
                if lower in ("quit", "exit", "q"):
                    break
                elif lower == "help":
                    output_func(HELP_TEXT)
                elif lower == "segments":
                    for name in SEGMENT_NAMES:
                        output_func(f"  - {name}")
                elif lower in ("show", "list"):
                    self.show(output_func)
                elif lower in ("reset", "all"):
                    self.reset_filters()
                    self.show(output_func)
                elif lower == "stats":
                    output_func(self.render_statistics())
                elif lower.startswith("segment "):
                    self.filter_by_segment(line[len("segment "):])
                    self.show(output_func)
                elif lower.startswith("dates "):
                    parts = line.split()
                    if len(parts) != 3:
                        raise ValueError("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    self.filter_by_date_range(parts[1], parts[2])
                    self.show(output_func)
                else:
                    output_func(f"Unknown command: {line}. Type 'help' for commands.")
            except ValueError as exc:
                output_func(f"Error: {exc}")
