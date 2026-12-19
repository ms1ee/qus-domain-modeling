"""Command-line tabular display with interactive filtering and detail links."""

import sys

import pandas as pd

from src.data_processor import SEGMENT_NAMES, compute_segment_statistics

REQUIRED_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
]
DISPLAY_COLUMNS = REQUIRED_COLUMNS
# Column headers shown in the table; data values are shown unchanged.
HEADER_RENAME = {"detail_link": "Data Detail Link"}
HELP_TEXT = """Commands:
  help                         show this help
  show                         show the table with the current filters
  segments                     list segment types (by name or number)
  segment <name|number>        filter by RFM segment type (empty argument clears it)
  dates <start> [end]          filter by transaction date range, YYYY-MM-DD (empty clears it)
  stats                        show segment statistics for all data
  reset                        clear all filters
  quit                         exit"""


class DataDisplay:
    """Displays processed high-value store data and supports interactive queries."""

    def __init__(self):
        self._data = None
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def load_processed_data(self, df):
        if not isinstance(df, pd.DataFrame):
            raise TypeError("df must be a pandas DataFrame")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        self._reset_filters()

        if self._data.empty:
            print("No high-value store transactions available to display.")
            return

        print(HELP_TEXT)
        self._print_view()
        if self._is_interactive():
            self._interactive_loop()

    @staticmethod
    def _is_interactive():
        try:
            return sys.stdin is not None and sys.stdin.isatty()
        except (AttributeError, ValueError, OSError):
            return False

    # ------------------------------------------------------------ filtering
    def _reset_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def _filtered_view(self):
        view = self._data
        if self._segment_filter:
            view = view[view["segment"].astype(str).str.casefold() == self._segment_filter.casefold()]
        if self._start_date is not None:
            view = view[view["trans_date"] >= self._start_date]
        if self._end_date is not None:
            view = view[view["trans_date"] < self._end_date + pd.Timedelta(days=1)]
        return view

    def _describe_filters(self):
        parts = []
        parts.append(f"segment={self._segment_filter}" if self._segment_filter else "segment=all")
        start = self._start_date.strftime("%Y-%m-%d") if self._start_date is not None else "*"
        end = self._end_date.strftime("%Y-%m-%d") if self._end_date is not None else "*"
        parts.append(f"dates={start}..{end}")
        return ", ".join(parts)

    # ------------------------------------------------------------ rendering
    def _print_view(self):
        view = self._filtered_view()
        print(f"Active filters: {self._describe_filters()}")
        if view.empty:
            print("No rows match the current filters.")
            return

        table = view[DISPLAY_COLUMNS].copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table = table.rename(columns=HEADER_RENAME)
        with pd.option_context(
            "display.max_rows", None,
            "display.max_columns", None,
            "display.width", 300,
            "display.max_colwidth", None,
        ):
            print(table.to_string(index=False))
        print(f"{len(table)} row(s)")

    def _print_segments(self):
        print("Segment types:")
        for idx, name in enumerate(SEGMENT_NAMES.values(), start=1):
            print(f"  {idx}. {name}")

    def _print_stats(self):
        stats = compute_segment_statistics(self._data)
        if stats.empty:
            print("No statistics available.")
            return
        with pd.option_context("display.width", 300, "display.max_columns", None):
            print(stats.to_string(index=False))

    # ------------------------------------------------------------ commands
    def _resolve_segment(self, argument):
        names = list(SEGMENT_NAMES.values())
        if argument.isdigit():
            index = int(argument)
            if 1 <= index <= len(names):
                return names[index - 1]
            return None
        for name in names:
            if name.casefold() == argument.casefold():
                return name
        return None

    def _set_segment(self, argument):
        if not argument:
            self._segment_filter = None
            self._print_view()
            return
        name = self._resolve_segment(argument)
        if name is None:
            print(f"Unknown segment '{argument}'. Type 'segments' to list the options.")
            return
        self._segment_filter = name
        self._print_view()

    def _parse_date(self, text):
        try:
            return pd.to_datetime(text, format="%Y-%m-%d")
        except (ValueError, TypeError):
            return None

    def _set_dates(self, argument):
        parts = argument.split()
        if not parts:
            self._start_date = None
            self._end_date = None
            self._print_view()
            return
        if len(parts) > 2:
            print("Usage: dates <start> [end]")
            return
        start = self._parse_date(parts[0])
        end = self._parse_date(parts[1]) if len(parts) == 2 else start
        if start is None or end is None:
            print("Dates must use the YYYY-MM-DD format.")
            return
        if start > end:
            print("Start date must not be later than end date.")
            return
        self._start_date = start
        self._end_date = end
        self._print_view()

    def _interactive_loop(self):
        while True:
            try:
                raw = input("query> ")
            except (EOFError, KeyboardInterrupt, OSError):
                print()
                break

            command, _, argument = raw.strip().partition(" ")
            command = command.lower()
            argument = argument.strip()

            if not command:
                continue
            if command in ("quit", "exit", "q"):
                break
            elif command == "help":
                print(HELP_TEXT)
            elif command == "show":
                self._print_view()
            elif command == "segments":
                self._print_segments()
            elif command == "segment":
                self._set_segment(argument)
            elif command == "dates":
                self._set_dates(argument)
            elif command == "stats":
                self._print_stats()
            elif command == "reset":
                self._reset_filters()
                self._print_view()
            else:
                print(f"Unknown command '{command}'. Type 'help' for the list of commands.")
