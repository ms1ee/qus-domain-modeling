"""Command-line tabular display and interactive query of processed store data."""

import pandas as pd

from data_processor import DataProcessor


class DataDisplay:
    """Shows processed high-value store data as tables and supports interactive filtering."""

    REQUIRED_COLUMNS = [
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
        "amount",
    ]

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

    DISPLAY_RENAME = {
        "segment": "rfm_segment",
        "monetary": "avg_monthly_amount",
    }

    HELP_TEXT = (
        "Commands:\n"
        "  show                      - show the table with current filters\n"
        "  segment <name>            - filter by RFM segment type (e.g. segment High-Value Customer)\n"
        "  segment all               - clear the segment filter\n"
        "  date <YYYY-MM-DD> <YYYY-MM-DD> - filter transaction date range (inclusive)\n"
        "  date all                  - clear the date filter\n"
        "  stats                     - show segment store-count and amount proportions\n"
        "  reset                     - clear all filters\n"
        "  help                      - show this help\n"
        "  quit                      - exit"
    )

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    # ------------------------------------------------------------------ #
    # Loading and filtering
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError("Processed data is missing columns: {}".format(missing))
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.reset_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    def set_segment_filter(self, segment):
        self.segment_filter = segment

    def set_date_range(self, start, end):
        start_ts = pd.Timestamp(start) if start else None
        end_ts = pd.Timestamp(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        self.date_start = start_ts
        self.date_end = end_ts

    def get_filtered_data(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded.")
        df = self.data
        if self.segment_filter:
            df = df[df["segment"] == self.segment_filter]
        if self.date_start is not None:
            df = df[df["trans_date"] >= self.date_start]
        if self.date_end is not None:
            df = df[df["trans_date"] < self.date_end + pd.Timedelta(days=1)]
        return df

    # ------------------------------------------------------------------ #
    # Rendering
    # ------------------------------------------------------------------ #
    def build_table(self, df=None):
        source = self.get_filtered_data() if df is None else df
        table = source[self.DISPLAY_COLUMNS].copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].round(2)
        table = table.rename(columns=self.DISPLAY_RENAME)
        return table.reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        with pd.option_context(
            "display.max_columns", None,
            "display.width", 250,
            "display.max_colwidth", None,
        ):
            return table.to_string(index=False)

    def render_statistics(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded.")
        stats = DataProcessor().segment_statistics(self.data)
        with pd.option_context("display.width", 250):
            return stats.to_string(index=False)

    def print_table(self):
        print(self.render_table())

    def _current_filter_text(self):
        seg = self.segment_filter if self.segment_filter else "all"
        start = self.date_start.strftime("%Y-%m-%d") if self.date_start is not None else "any"
        end = self.date_end.strftime("%Y-%m-%d") if self.date_end is not None else "any"
        return "Filters -> segment: {} | date: {} to {}".format(seg, start, end)

    # ------------------------------------------------------------------ #
    # Interactive query
    # ------------------------------------------------------------------ #
    def _match_segment(self, name):
        target = name.strip().lower()
        for seg in DataProcessor.SEGMENT_TYPES:
            if seg.lower() == target:
                return seg
        return None

    def _handle_command(self, line, output):
        parts = line.strip().split()
        if not parts:
            return True
        cmd = parts[0].lower()
        args = parts[1:]

        if cmd in ("quit", "exit", "q"):
            return False
        if cmd == "help":
            output(self.HELP_TEXT)
        elif cmd in ("show", "list"):
            output(self._current_filter_text())
            output(self.render_table())
        elif cmd == "segment":
            name = " ".join(args)
            if not name or name.lower() in ("all", "none", "clear"):
                self.set_segment_filter(None)
            else:
                matched = self._match_segment(name)
                if matched is None:
                    output("Unknown segment '{}'. Valid types:".format(name))
                    for seg in DataProcessor.SEGMENT_TYPES:
                        output("  - " + seg)
                    return True
                self.set_segment_filter(matched)
            output(self._current_filter_text())
            output(self.render_table())
        elif cmd == "date":
            if len(args) == 1 and args[0].lower() in ("all", "clear", "none"):
                self.date_start = None
                self.date_end = None
            elif len(args) == 2:
                try:
                    self.set_date_range(args[0], args[1])
                except (ValueError, TypeError) as exc:
                    output("Invalid date range: {}".format(exc))
                    return True
            else:
                output("Usage: date <YYYY-MM-DD> <YYYY-MM-DD> | date all")
                return True
            output(self._current_filter_text())
            output(self.render_table())
        elif cmd == "stats":
            output(self.render_statistics())
        elif cmd == "reset":
            self.reset_filters()
            output(self._current_filter_text())
            output(self.render_table())
        else:
            output("Unknown command '{}'. Type 'help' for the command list.".format(cmd))
        return True

    def run_interactive(self, input_func=input, output_func=print):
        if self.data is None:
            raise RuntimeError("No processed data loaded.")
        output_func(self.HELP_TEXT)
        output_func(self._current_filter_text())
        output_func(self.render_table())
        while True:
            try:
                line = input_func("query> ")
            except EOFError:
                break
            if not self._handle_command(line, output_func):
                break
        output_func("Goodbye.")
