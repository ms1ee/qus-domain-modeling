"""Command-line display and interactive querying of processed store data."""
import pandas as pd

from data_processor import SEGMENT_MAP

SEGMENT_NAMES = list(dict.fromkeys(SEGMENT_MAP.values()))

DISPLAY_COLUMNS = [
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

HELP_TEXT = """Commands:
  show                       Show the current filtered table
  segments                   Show segment statistics (store and amount proportions)
  segment <name>             Filter by segment type, e.g. segment High-Value Customer
  dates <start> <end>        Filter by transaction date range (YYYY-MM-DD, use - for open end)
  reset                      Clear all filters
  help                       Show this help
  quit                       Exit"""


class DataDisplay:
    """Renders processed data as a table and supports interactive filtering."""

    def __init__(self):
        self.processed_df = pd.DataFrame()
        self.current_df = pd.DataFrame()
        self.segment_filter = None
        self.date_range = None

    def load_processed_data(self, df):
        self.processed_df = df.copy() if df is not None else pd.DataFrame()
        self.segment_filter = None
        self.date_range = None
        self.current_df = self.processed_df

        if self.processed_df.empty:
            print("No high-value store transactions available after processing.")
            return

        print(f"Loaded {len(self.processed_df)} transaction rows.")
        self._render()
        try:
            self._interactive_loop()
        except (OSError, RuntimeError):
            # Non-interactive environment (no usable stdin): keep the rendered table.
            pass

    # ------------------------------------------------------------------ #
    # Filtering
    # ------------------------------------------------------------------ #
    def filter_by_segment(self, segment):
        if segment is None:
            self.segment_filter = None
        else:
            self.segment_filter = self._match_segment(segment)
        return self.apply_filters()

    def _match_segment(self, text):
        wanted = text.strip().lower()
        for name in SEGMENT_NAMES:
            if name.lower() == wanted:
                return name
        return text.strip()

    def filter_by_date_range(self, start=None, end=None):
        if start is None and end is None:
            self.date_range = None
        else:
            self.date_range = (start, end)
        return self.apply_filters()

    def apply_filters(self):
        df = self.processed_df
        if df.empty:
            self.current_df = df
            return df.copy()

        mask = pd.Series(True, index=df.index)
        if self.segment_filter is not None:
            mask &= df["segment"] == self.segment_filter
        if self.date_range is not None:
            start, end = self.date_range
            dates = pd.to_datetime(df["trans_date"])
            if start is not None:
                mask &= dates >= pd.Timestamp(start)
            if end is not None:
                mask &= dates <= pd.Timestamp(end)

        self.current_df = df[mask].copy()
        return self.current_df.copy()

    # ------------------------------------------------------------------ #
    # Statistics and formatting
    # ------------------------------------------------------------------ #
    @staticmethod
    def segment_statistics(df):
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if df is None or df.empty:
            return pd.DataFrame(columns=columns)

        total_stores = df["store_id"].nunique()
        total_amount = df["amount"].sum()
        grouped = df.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        )
        grouped = grouped.reindex(SEGMENT_NAMES, fill_value=0)
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = grouped["amount_total"] / total_amount if total_amount else 0.0
        grouped = grouped.reset_index().rename(columns={"index": "segment"})
        grouped["store_ratio"] = grouped["store_ratio"].round(4)
        grouped["amount_ratio"] = grouped["amount_ratio"].round(4)
        grouped["amount_total"] = grouped["amount_total"].round(2)
        return grouped[columns]

    def format_table(self, df):
        if df is None or df.empty:
            return "(no rows match the current filters)"
        table = df.copy()
        table = table.sort_values(["biz_id", "trans_date"], kind="mergesort")
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["avg_monthly_amount"] = table["monetary"].astype(float).round(2)
        cols = [c for c in DISPLAY_COLUMNS if c in table.columns]
        # Full-width output: no column truncation, so the detail link is shown completely.
        return table[cols].to_string(index=False)

    def _render(self):
        print()
        print(f"Active filters -> segment: {self.segment_filter or 'ALL'}, "
              f"dates: {self._format_range()}")
        print(f"Rows shown: {len(self.current_df)}")
        print(self.format_table(self.current_df))
        print()

    def _format_range(self):
        if self.date_range is None:
            return "ALL"
        start, end = self.date_range
        s = start.strftime("%Y-%m-%d") if start is not None else "-"
        e = end.strftime("%Y-%m-%d") if end is not None else "-"
        return f"{s} to {e}"

    def _print_segment_statistics(self):
        stats = self.segment_statistics(self.processed_df)
        print()
        print("Segment statistics (all processed data):")
        print(stats.to_string(index=False))
        print()

    # ------------------------------------------------------------------ #
    # Interaction
    # ------------------------------------------------------------------ #
    def _parse_date(self, text):
        if text is None or text.strip() in ("", "-"):
            return None
        parsed = pd.to_datetime(text.strip(), errors="coerce")
        if pd.isna(parsed):
            raise ValueError(f"Invalid date: {text}")
        return parsed

    def _interactive_loop(self):
        print(HELP_TEXT)
        while True:
            try:
                raw = input("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break

            line = raw.strip()
            if not line:
                continue
            parts = line.split(maxsplit=1)
            command = parts[0].lower()
            argument = parts[1] if len(parts) > 1 else ""

            try:
                if command in ("quit", "exit", "q"):
                    break
                elif command == "help":
                    print(HELP_TEXT)
                    continue
                elif command == "segments":
                    self._print_segment_statistics()
                    continue
                elif command == "reset":
                    self.segment_filter = None
                    self.date_range = None
                    self.apply_filters()
                elif command == "segment":
                    if not argument:
                        print("Usage: segment <name>")
                        continue
                    self.filter_by_segment(argument)
                elif command == "dates":
                    tokens = argument.split()
                    if len(tokens) != 2:
                        print("Usage: dates <start> <end>")
                        continue
                    start = self._parse_date(tokens[0])
                    end = self._parse_date(tokens[1])
                    self.filter_by_date_range(start, end)
                elif command == "show":
                    pass
                else:
                    print(f"Unknown command: {command}. Type 'help' for options.")
                    continue
            except ValueError as exc:
                print(f"Error: {exc}")
                continue

            self._render()
