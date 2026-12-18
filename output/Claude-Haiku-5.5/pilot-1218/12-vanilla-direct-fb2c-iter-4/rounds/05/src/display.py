"""Command-line display and interactive query for processed store analytics."""

import pandas as pd

try:
    from .data_processor import SEGMENT_NAMES
except ImportError:  # imported as top-level module from src/
    from data_processor import SEGMENT_NAMES

# (source column, displayed column name) in the PRD display order.
DISPLAY_SPEC = [
    ("biz_id", "Business Group"),
    ("trans_date", "Trans Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Organizational Structure"),
    ("private_domain_type", "Private Domain Type"),
    ("segment", "RFM Segmentation Type"),
    ("monetary", "Average Monthly Transaction Amount"),
    ("value_tag", "value_tag"),
    ("detail_link", "Data Detail Link"),
]
DISPLAY_COLUMNS = [src for src, _ in DISPLAY_SPEC]
HEADERS = {src: name for src, name in DISPLAY_SPEC}

HELP_TEXT = """Commands:
  help                      show this help
  segments                  list segment types
  segment <name>            filter by segment type (e.g. segment High-Value Customer)
  dates <start> <end>       filter by trans date range, YYYY-MM-DD (inclusive)
  dates all                 clear date range filter
  reset                     clear all filters
  show                      show the current filtered table
  quit                      exit"""


class DataDisplay:
    """Holds processed data, applies filters and renders tables."""

    def __init__(self):
        self.data = None
        self.view = None
        self.processed_data = None
        self.table = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        """Load processed data and immediately render the full table."""
        self.data = df.copy()
        self.processed_data = self.data
        self.view = self.data.copy()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        self.table = self.get_table(self.data)
        print(self.format_table())

    def _require_loaded(self):
        if self.data is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    def get_table(self, df=None):
        """Return the display table as a DataFrame with PRD column names, ordered by biz_id and trans_date."""
        data = self.view if df is None else df
        if data is None:
            return pd.DataFrame(columns=[name for _, name in DISPLAY_SPEC])
        table = data.reindex(columns=DISPLAY_COLUMNS).copy()
        table = table.sort_values(["biz_id", "trans_date"], kind="mergesort")
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        return table.rename(columns=HEADERS).reset_index(drop=True)

    def filter_by_segment(self, segment):
        self._require_loaded()
        self.segment_filter = segment
        self.apply_filters()
        return self.view

    def filter_by_date_range(self, start=None, end=None):
        self._require_loaded()
        self.start_date = pd.Timestamp(start) if start is not None else None
        self.end_date = pd.Timestamp(end) if end is not None else None
        self.apply_filters()
        return self.view

    def reset_filters(self):
        self._require_loaded()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        self.apply_filters()
        return self.view

    def apply_filters(self):
        self._require_loaded()
        view = self.data
        if self.segment_filter:
            view = view[view["segment"] == self.segment_filter]
        dates = pd.to_datetime(view["trans_date"])
        if self.start_date is not None:
            view = view[dates >= self.start_date.normalize()]
            dates = pd.to_datetime(view["trans_date"])
        if self.end_date is not None:
            view = view[dates < self.end_date.normalize() + pd.Timedelta(days=1)]
        self.view = view.copy()
        self.table = self.get_table(self.view)
        return self.view

    def format_table(self, df=None):
        data = self.view if df is None else df
        if data is None or data.empty:
            return "No records match the current filters."
        table = self.get_table(data)
        table["Average Monthly Transaction Amount"] = table[
            "Average Monthly Transaction Amount"
        ].map(lambda v: "-" if pd.isna(v) else f"{v:,.2f}")
        return table.to_string(index=False, na_rep="-")

    def display_table(self, df=None):
        print(self.format_table(df))

    def show(self, output_func=print):
        self._require_loaded()
        filters = []
        if self.segment_filter:
            filters.append(f"segment={self.segment_filter}")
        if self.start_date is not None:
            filters.append(f"start={self.start_date:%Y-%m-%d}")
        if self.end_date is not None:
            filters.append(f"end={self.end_date:%Y-%m-%d}")
        output_func(
            f"Filters: {', '.join(filters) if filters else 'none'} | "
            f"rows: {len(self.view)}"
        )
        output_func(self.format_table())

    def run_interactive(self, input_func=input, output_func=print):
        self._require_loaded()
        output_func(HELP_TEXT)
        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("\nExit.")
                break
            if not line:
                continue

            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
            elif cmd == "segments":
                for name in SEGMENT_NAMES:
                    output_func(f"  - {name}")
            elif cmd == "segment":
                if not arg:
                    output_func("Usage: segment <name>")
                    continue
                matched = [s for s in SEGMENT_NAMES if s.lower() == arg.lower()]
                if not matched:
                    output_func(f"Unknown segment '{arg}'. Use 'segments' to list valid names.")
                    continue
                self.filter_by_segment(matched[0])
                self.show(output_func)
            elif cmd == "dates":
                if arg.lower() in ("", "all"):
                    self.filter_by_date_range(None, None)
                    self.show(output_func)
                    continue
                tokens = arg.split()
                if len(tokens) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                start = pd.to_datetime(tokens[0], format="%Y-%m-%d", errors="coerce")
                end = pd.to_datetime(tokens[1], format="%Y-%m-%d", errors="coerce")
                if pd.isna(start) or pd.isna(end):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if start > end:
                    output_func("Start date must not be after end date.")
                    continue
                self.filter_by_date_range(start, end)
                self.show(output_func)
            elif cmd == "reset":
                self.reset_filters()
                self.show(output_func)
            elif cmd == "show":
                self.show(output_func)
            else:
                output_func(f"Unknown command '{cmd}'.")
                output_func(HELP_TEXT)
