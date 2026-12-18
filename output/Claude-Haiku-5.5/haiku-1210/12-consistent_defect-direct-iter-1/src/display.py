"""Command-line tabular display and interactive query of processed store data."""

import pandas as pd

from src.data_processor import SEGMENT_TYPES, segment_statistics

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

HELP_TEXT = """Commands:
  show                     display the table with current filters
  segments                 show segment statistics (store share and amount share)
  segment <name>           filter by segment type, e.g. segment High-Value Customer
  segment all              clear the segment filter
  dates <start> <end>      filter by transaction date range (YYYY-MM-DD)
  dates all                clear the date filter
  reset                    clear all filters
  help                     show this help
  quit                     exit
"""


class DataDisplay:
    """Holds processed data and renders filtered tables to the command line."""

    def __init__(self):
        self._data = pd.DataFrame(columns=DISPLAY_COLUMNS)
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ------------------------------------------------------------- loading
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in DISPLAY_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.reset_filters()

    def reset_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ------------------------------------------------------------ filtering
    def segment_types(self):
        if self._data.empty:
            return []
        present = set(self._data["segment"].dropna().unique())
        return [s for s in SEGMENT_TYPES if s in present]

    def set_segment_filter(self, segment):
        self._segment_filter = segment if segment else None

    def set_date_range(self, start=None, end=None):
        self._start_date = pd.Timestamp(start) if start else None
        self._end_date = pd.Timestamp(end) if end else None

    def filter_data(self, segment=None, start_date=None, end_date=None):
        data = self._data
        if segment:
            data = data[data["segment"] == segment]
        if start_date is not None:
            data = data[data["trans_date"] >= pd.Timestamp(start_date)]
        if end_date is not None:
            data = data[data["trans_date"] <= pd.Timestamp(end_date)]
        return data

    # ------------------------------------------------------------- rendering
    def build_table(self, df=None):
        if df is None:
            df = self.filter_data(self._segment_filter, self._start_date, self._end_date)
        table = df[DISPLAY_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        return table.reset_index(drop=True)

    def render_table(self):
        table = self.build_table()
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def render_segment_statistics(self):
        stats = segment_statistics(self._data)
        if stats.empty:
            return "No segment statistics available."
        view = stats.copy()
        view["store_ratio"] = (view["store_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_ratio"] = (view["amount_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_total"] = view["amount_total"].round(2)
        return view.to_string(index=False)

    def status_line(self):
        seg = self._segment_filter or "all"
        start = self._start_date.strftime("%Y-%m-%d") if self._start_date is not None else "any"
        end = self._end_date.strftime("%Y-%m-%d") if self._end_date is not None else "any"
        return f"[filters] segment={seg} | dates={start} .. {end}"

    # ----------------------------------------------------------- interaction
    def run_interactive(self, input_func=input, output_func=print):
        output_func(HELP_TEXT)
        output_func(self.render_table())
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if line is None:
                break
            parts = line.strip().split(maxsplit=1)
            if not parts:
                continue
            command = parts[0].lower()
            argument = parts[1].strip() if len(parts) > 1 else ""

            if command in ("quit", "exit", "q"):
                break
            elif command == "help":
                output_func(HELP_TEXT)
            elif command == "show":
                output_func(self.status_line())
                output_func(self.render_table())
            elif command == "segments":
                output_func(self.render_segment_statistics())
            elif command == "segment":
                if argument.lower() in ("", "all", "none"):
                    self.set_segment_filter(None)
                elif argument in SEGMENT_TYPES:
                    self.set_segment_filter(argument)
                else:
                    output_func(f"Unknown segment '{argument}'. Options: {', '.join(SEGMENT_TYPES)}")
                    continue
                output_func(self.status_line())
                output_func(self.render_table())
            elif command == "dates":
                tokens = argument.split()
                if not tokens or tokens[0].lower() in ("all", "none"):
                    self.set_date_range(None, None)
                elif len(tokens) == 2:
                    try:
                        start = pd.Timestamp(tokens[0])
                        end = pd.Timestamp(tokens[1])
                    except (ValueError, TypeError):
                        output_func("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    if start > end:
                        output_func("Start date must not be after end date.")
                        continue
                    self.set_date_range(start, end)
                else:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates all")
                    continue
                output_func(self.status_line())
                output_func(self.render_table())
            elif command == "reset":
                self.reset_filters()
                output_func(self.status_line())
                output_func(self.render_table())
            else:
                output_func(f"Unknown command '{command}'. Type 'help' for the command list.")
