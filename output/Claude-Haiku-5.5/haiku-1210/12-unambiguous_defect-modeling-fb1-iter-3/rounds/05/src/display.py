"""Command-line display and interactive query for processed store analytics."""
import pandas as pd

# (internal column, header label) in display order; detail link is last.
DISPLAY_COLUMNS = [
    ("biz_id", "Business Group"),
    ("trans_date", "Trans Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Structure"),
    ("private_domain_type", "Private Domain Type"),
    ("segment", "RFM Segment"),
    ("monetary", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("detail_link", "Data Detail Link"),
]

HELP_TEXT = """Commands:
  help                         show this help
  segments                     list RFM segment types with store counts
  segment <name>               filter by segment type (e.g. segment High-Value Customer)
  segment all                  clear the segment filter
  dates <start> <end>          filter by trans_date range, YYYY-MM-DD (inclusive)
  dates all                    clear the date filter
  reset                        clear all filters
  show                         redisplay the current table
  quit                         exit"""


class DataDisplay:
    """Displays processed analytics as a table and supports interactive filtering."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment = None
        self._date_start = None
        self._date_end = None

    def load_processed_data(self, df):
        """Load processed records and display the tabular view immediately."""
        if df is None:
            raise ValueError("df must not be None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data.reset_index(drop=True)
        self._segment = None
        self._date_start = None
        self._date_end = None
        self.render(print)

    # ------------------------------------------------------------ filtering
    def filter_by_segment(self, df, segment):
        if segment is None or "segment" not in df.columns:
            return df
        return df[df["segment"] == segment]

    def filter_by_date_range(self, df, start=None, end=None):
        if "trans_date" not in df.columns:
            return df
        result = df
        if start is not None:
            result = result[result["trans_date"] >= pd.to_datetime(start)]
        if end is not None:
            result = result[result["trans_date"] <= pd.to_datetime(end)]
        return result

    def current_view(self):
        view = self._data
        view = self.filter_by_segment(view, self._segment)
        view = self.filter_by_date_range(view, self._date_start, self._date_end)
        return view

    # -------------------------------------------------------------- table
    def build_table(self, df=None):
        data = self._data if df is None else df
        if data.empty:
            return pd.DataFrame(columns=[label for _, label in DISPLAY_COLUMNS])
        table = data.copy()
        for col, _ in DISPLAY_COLUMNS:
            if col not in table.columns:
                table[col] = None
        table = table.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        table = table[[col for col, _ in DISPLAY_COLUMNS]]
        table = table.rename(columns=dict(DISPLAY_COLUMNS))
        return table.reset_index(drop=True)

    def format_table(self, table):
        if table.empty:
            return "(no records match the current filters)"
        return table.to_string(index=False)

    def render(self, output_func=print):
        view = self.current_view()
        filters = []
        filters.append(f"segment={self._segment or 'all'}")
        if self._date_start or self._date_end:
            filters.append(f"dates={self._date_start or '...'} to {self._date_end or '...'}")
        else:
            filters.append("dates=all")
        output_func(f"High-value store records: {len(view)} of {len(self._data)} "
                    f"| filters: {', '.join(filters)}")
        output_func(self.format_table(self.build_table(view)))

    # --------------------------------------------------------- interaction
    def _match_segment(self, name):
        segments = self._data["segment"].dropna().unique() if "segment" in self._data.columns else []
        for seg in segments:
            if str(seg).lower() == name.lower():
                return seg
        return None

    def _handle_command(self, line, output_func):
        """Returns False when the session should end."""
        stripped = line.strip()
        if not stripped:
            return True
        parts = stripped.split()
        cmd = parts[0].lower()

        if cmd in ("quit", "exit", "q"):
            return False
        if cmd == "help":
            output_func(HELP_TEXT)
            return True
        if cmd == "segments":
            if "segment" in self._data.columns and not self._data.empty:
                counts = self._data.drop_duplicates("store_id")["segment"].value_counts()
                output_func(counts.to_string())
            else:
                output_func("No segment data available.")
            return True
        if cmd == "segment":
            name = stripped[len(parts[0]):].strip()
            if name.lower() in ("", "all", "none"):
                self._segment = None
            else:
                matched = self._match_segment(name)
                if matched is None:
                    output_func(f"Unknown segment type: {name}")
                    return True
                self._segment = matched
            self.render(output_func)
            return True
        if cmd == "dates":
            if len(parts) == 2 and parts[1].lower() == "all":
                self._date_start = None
                self._date_end = None
            elif len(parts) == 3:
                try:
                    start = pd.to_datetime(parts[1], format="%Y-%m-%d")
                    end = pd.to_datetime(parts[2], format="%Y-%m-%d")
                except (ValueError, TypeError):
                    output_func("Dates must be in YYYY-MM-DD format.")
                    return True
                if start > end:
                    output_func("Start date must not be later than end date.")
                    return True
                self._date_start = start
                self._date_end = end
            else:
                output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates all")
                return True
            self.render(output_func)
            return True
        if cmd == "reset":
            self._segment = None
            self._date_start = None
            self._date_end = None
            self.render(output_func)
            return True
        if cmd == "show":
            self.render(output_func)
            return True

        output_func(f"Unknown command: {cmd}. Type 'help' for the command list.")
        return True

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive loop: filters by segment type or date range with live table updates."""
        if self._data.empty:
            output_func("No processed records to display.")
            return
        output_func(HELP_TEXT)
        self.render(output_func)
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if not self._handle_command(line, output_func):
                break
