"""Command-line tabular display and interactive filtering of processed results."""

import pandas as pd

from data_processor import DataProcessor


class DataDisplay:
    """Presents processed store analytics as tables and supports interactive queries."""

    # (internal column, display header); detail link is always the last column.
    TABLE_COLUMNS = [
        ("biz_id", "Business Group"),
        ("trans_date", "Trans Date"),
        ("store_id", "Store ID"),
        ("brand_name", "Brand"),
        ("org_path", "Org Path"),
        ("private_domain_type", "Private Domain Type"),
        ("segment", "RFM Segment"),
        ("monetary", "Avg Monthly Amount"),
        ("value_tag", "Value Tag"),
        ("detail_link", "Data Detail Link"),
    ]

    HELP_TEXT = (
        "Commands:\n"
        "  show                      - show the current filtered table\n"
        "  segment <name>            - filter by RFM segment (e.g. High-Value Customer)\n"
        "  dates <start> <end>       - filter by trans_date range (YYYY-MM-DD, use - for open)\n"
        "  clear                     - remove all filters\n"
        "  stats                     - show segment statistics\n"
        "  help                      - show this help\n"
        "  quit                      - exit"
    )

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def load_processed_data(self, df):
        data = df.copy() if df is not None else pd.DataFrame()
        if "trans_date" in data.columns and not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
        if sort_cols and not data.empty:
            data = data.sort_values(sort_cols, kind="mergesort").reset_index(drop=True)
        self._data = data
        self.reset_filters()

    def reset_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def filter_by_segment(self, segment):
        text = (segment or "").strip()
        self._segment_filter = text or None

    def filter_by_date_range(self, start=None, end=None):
        self._start_date = self._parse_date(start) if start else None
        self._end_date = self._parse_date(end) if end else None

    @staticmethod
    def _parse_date(text):
        if text is None:
            return None
        text = str(text).strip()
        if not text or text == "-":
            return None
        return pd.Timestamp(text).normalize()

    def get_filtered_data(self):
        data = self._data
        if data.empty:
            return data
        if self._segment_filter and "segment" in data.columns:
            wanted = self._segment_filter.lower()
            data = data[data["segment"].astype(str).str.lower() == wanted]
        if self._start_date is not None and "trans_date" in data.columns:
            data = data[data["trans_date"] >= self._start_date]
        if self._end_date is not None and "trans_date" in data.columns:
            data = data[data["trans_date"] < self._end_date + pd.Timedelta(days=1)]
        return data

    def build_table(self, df=None):
        data = self.get_filtered_data() if df is None else df
        columns = [c for c, _ in self.TABLE_COLUMNS if c in data.columns]
        table = data[columns].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        headers = {c: h for c, h in self.TABLE_COLUMNS}
        return table.rename(columns=headers).reset_index(drop=True)

    def render_table(self, df=None):
        data = self.get_filtered_data() if df is None else df
        if data is None or data.empty:
            return "No records match the current filters."
        table = self.build_table(data)
        with pd.option_context("display.max_colwidth", None, "display.width", 300):
            return table.to_string(index=False)

    def render_segment_statistics(self):
        if self._data.empty:
            return "No segment statistics available."
        stats = DataProcessor().segment_statistics(self._data)
        display = stats.copy()
        display["store_count_proportion"] = (display["store_count_proportion"] * 100).round(2)
        display["amount_contribution_proportion"] = (
            display["amount_contribution_proportion"] * 100
        ).round(2)
        display = display.rename(
            columns={
                "store_count_proportion": "store_share_%",
                "amount_contribution_proportion": "amount_share_%",
            }
        )
        with pd.option_context("display.width", 300):
            return display.to_string(index=False)

    def _status_line(self):
        filtered = self.get_filtered_data()
        segment = self._segment_filter or "All"
        start = self._start_date.strftime("%Y-%m-%d") if self._start_date is not None else "-"
        end = self._end_date.strftime("%Y-%m-%d") if self._end_date is not None else "-"
        return (
            f"Filters -> segment: {segment} | dates: {start} to {end} | "
            f"rows: {len(filtered)} of {len(self._data)}"
        )

    def _print_view(self, output_func):
        output_func(self._status_line())
        output_func(self.render_table())

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive loop; each command re-renders the filtered table."""
        output_func(self.HELP_TEXT)
        self._print_view(output_func)
        while True:
            try:
                line = input_func("\nquery> ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if not line:
                continue
            command, _, argument = line.partition(" ")
            command = command.lower()
            argument = argument.strip()
            try:
                if command in ("quit", "exit", "q"):
                    break
                elif command == "help":
                    output_func(self.HELP_TEXT)
                elif command == "show":
                    self._print_view(output_func)
                elif command == "segment":
                    self.filter_by_segment(argument)
                    self._print_view(output_func)
                elif command == "dates":
                    parts = argument.split()
                    if len(parts) != 2:
                        output_func("Usage: dates <start> <end>  (use - for an open bound)")
                        continue
                    self.filter_by_date_range(parts[0], parts[1])
                    self._print_view(output_func)
                elif command == "clear":
                    self.reset_filters()
                    self._print_view(output_func)
                elif command == "stats":
                    output_func(self.render_segment_statistics())
                else:
                    output_func(f"Unknown command: {command}. Type 'help' for options.")
            except (ValueError, TypeError) as exc:
                output_func(f"Invalid input: {exc}")
