"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd

from src.data_processor import DataProcessor


class DataDisplay:
    """Renders the processed analytics table and supports interactive filtering."""

    TABLE_COLUMNS = [
        "biz_id",
        "trans_date",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "segment",
        "avg_monthly_amount",
        "value_tag",
        "detail_link",
    ]

    HELP_TEXT = (
        "Commands:\n"
        "  segment <name>            filter by RFM segment type (empty name clears)\n"
        "  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range\n"
        "  dates clear               clear the date range filter\n"
        "  stats                     show segment statistics for all data\n"
        "  all                       clear all filters\n"
        "  help                      show this help\n"
        "  quit                      exit"
    )

    def __init__(self):
        self._data = None
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ----------------------------------------------------------------- loading
    def load_processed_data(self, df):
        data = df.copy()
        if not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def _check_loaded(self):
        if self._data is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    # ---------------------------------------------------------------- filters
    @staticmethod
    def filter_by_segment(df, segment_name):
        if not segment_name:
            return df
        mask = df["segment"].astype(str).str.lower() == segment_name.strip().lower()
        return df[mask]

    @staticmethod
    def filter_by_date_range(df, start, end):
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        mask = (df["trans_date"] >= start_ts) & (df["trans_date"] <= end_ts)
        return df[mask]

    def _current_view(self):
        view = self._data
        if self._segment_filter:
            view = self.filter_by_segment(view, self._segment_filter)
        if self._start_date is not None and self._end_date is not None:
            view = self.filter_by_date_range(view, self._start_date, self._end_date)
        return view

    # ---------------------------------------------------------------- display
    def _prepare_table(self, df):
        if df is None or df.empty:
            return pd.DataFrame(columns=self.TABLE_COLUMNS)
        table = df.sort_values(["biz_id", "trans_date", "store_id"]).copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["avg_monthly_amount"] = table["monetary"].round(2)
        return table[self.TABLE_COLUMNS]

    def show_table(self, df=None):
        self._check_loaded()
        view = self._data if df is None else df
        table = self._prepare_table(view)
        print(table.to_string(index=False))
        print(f"\nRows: {len(table)}")

    def show_segment_statistics(self, df=None):
        self._check_loaded()
        source = self._data if df is None else df
        stats = DataProcessor().segment_statistics(source)
        if stats.empty:
            print("No segment statistics available.")
            return
        printable = stats.copy()
        printable["store_ratio"] = (printable["store_ratio"] * 100).round(2).astype(str) + "%"
        printable["amount_ratio"] = (printable["amount_ratio"] * 100).round(2).astype(str) + "%"
        printable["amount_total"] = printable["amount_total"].round(2)
        print("\nSegment statistics:")
        print(printable.to_string(index=False))

    def _render_current(self):
        view = self._current_view()
        filters = []
        if self._segment_filter:
            filters.append(f"segment='{self._segment_filter}'")
        if self._start_date is not None and self._end_date is not None:
            filters.append(f"dates={self._start_date}..{self._end_date}")
        print("\nFilters: " + (", ".join(filters) if filters else "none"))
        self.show_table(view)

    # ------------------------------------------------------------ interactive
    def run_interactive(self):
        self._check_loaded()
        print("\nInteractive query mode. Type 'help' for commands.")
        self._render_current()
        while True:
            try:
                line = input("\nquery> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue

            parts = line.split(None, 1)
            command = parts[0].lower()
            argument = parts[1].strip() if len(parts) > 1 else ""

            try:
                if command in ("quit", "exit", "q"):
                    break
                elif command == "help":
                    print(self.HELP_TEXT)
                    continue
                elif command == "all":
                    self._segment_filter = None
                    self._start_date = None
                    self._end_date = None
                elif command == "segment":
                    self._segment_filter = argument or None
                elif command == "dates":
                    if argument.lower() == "clear" or not argument:
                        self._start_date = None
                        self._end_date = None
                    else:
                        tokens = argument.split()
                        if len(tokens) != 2:
                            raise ValueError("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                        start_ts = pd.to_datetime(tokens[0])
                        end_ts = pd.to_datetime(tokens[1])
                        if start_ts > end_ts:
                            raise ValueError("Start date must not be later than end date.")
                        self._start_date = start_ts
                        self._end_date = end_ts
                elif command == "stats":
                    self.show_segment_statistics()
                    continue
                else:
                    print(f"Unknown command: {command}. Type 'help' for commands.")
                    continue
                self._render_current()
            except (ValueError, TypeError) as exc:
                print(f"Error: {exc}")
        print("Exiting interactive mode.")
