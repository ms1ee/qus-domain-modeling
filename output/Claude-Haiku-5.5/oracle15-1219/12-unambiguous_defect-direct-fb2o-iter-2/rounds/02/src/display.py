"""Command-line tabular display and interactive query for processed store analytics."""

import pandas as pd

DISPLAY_COLUMN_MAP = [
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

HELP_TEXT = """Commands:
  help                         show this help
  show                         show the table with the current filters
  segments                     list available RFM segment types
  segment <name>               filter by segment type (e.g. High-Value Customer)
  dates <start> <end>          filter by transaction date range (YYYY-MM-DD)
  reset                        clear all filters
  stats                        segment store-count and amount-contribution statistics
  quit                         exit
"""


def _parse_date(value):
    ts = pd.to_datetime(str(value).strip(), errors="coerce")
    if pd.isna(ts):
        raise ValueError(f"Invalid date: {value}")
    return pd.Timestamp(ts).normalize()


class DataDisplay:
    """Presents processed transaction data as a table and supports interactive filtering."""

    def __init__(self):
        self._data = None
        self._segment_filter = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        self._data = df.copy() if df is not None else None
        self.reset_filters()

    def _check_loaded(self):
        if self._data is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    def filtered_data(self):
        """Return processed rows matching the currently active filters."""
        self._check_loaded()
        df = self._data
        if self._segment_filter is not None:
            df = df.loc[df["segment"] == self._segment_filter]
        if self._start is not None and self._end is not None:
            trans = pd.to_datetime(df["trans_date"])
            df = df.loc[(trans >= self._start) & (trans <= self._end)]
        return df.copy()

    def filter_by_segment(self, segment):
        self._check_loaded()
        available = {str(s).lower(): s for s in self._data["segment"].dropna().unique()}
        key = str(segment).strip().lower()
        if key not in available:
            raise ValueError(f"Unknown segment: {segment}. Available: {', '.join(sorted(available.values()))}")
        self._segment_filter = available[key]
        return self.filtered_data()

    def filter_by_date_range(self, start, end):
        self._check_loaded()
        start_ts = _parse_date(start)
        end_ts = _parse_date(end)
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        self._start = start_ts
        self._end = end_ts
        return self.filtered_data()

    def reset_filters(self):
        self._segment_filter = None
        self._start = None
        self._end = None

    def available_segments(self):
        self._check_loaded()
        return sorted(self._data["segment"].dropna().unique().tolist())

    def build_table(self, df=None):
        """Return a display-ready table sorted by business group and transaction date."""
        if df is None:
            df = self.filtered_data()
        cols = [c for c, _ in DISPLAY_COLUMN_MAP if c in df.columns]
        table = df[cols].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in table.columns]
        if sort_cols:
            table = table.sort_values(sort_cols, kind="mergesort")
        table = table.reset_index(drop=True)
        rename = {c: label for c, label in DISPLAY_COLUMN_MAP if c in table.columns}
        table = table.rename(columns=rename)
        # Ensure the detail link column is last.
        link_label = "Data Detail Link"
        if link_label in table.columns:
            ordered = [c for c in table.columns if c != link_label] + [link_label]
            table = table[ordered]
        return table

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "(no rows match the current filters)"
        return table.to_string(index=False)

    def show_table(self, df=None):
        print(self.render_table(df))

    def segment_statistics(self):
        """Store-count proportion and transaction amount contribution per segment (unfiltered)."""
        self._check_loaded()
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        df = self._data
        if df.empty:
            return pd.DataFrame(columns=columns)
        total_stores = df["store_id"].nunique()
        total_amount = float(pd.to_numeric(df["amount"], errors="coerce").sum())
        grouped = (
            df.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_total=("amount", "sum"))
            .reset_index()
        )
        grouped["store_ratio"] = (grouped["store_count"] / total_stores).round(4)
        grouped["amount_ratio"] = (
            (grouped["amount_total"] / total_amount).round(4) if total_amount > 0 else 0.0
        )
        return grouped[columns]

    def show_segment_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            print("(no segment statistics available)")
        else:
            print(stats.to_string(index=False))

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop. Filtered results are re-rendered after every command."""
        self._check_loaded()
        output_func("Retail High-Value Store Operations Analytics")
        output_func(HELP_TEXT)
        self.show_table()
        while True:
            try:
                line = input_func("query> ")
            except EOFError:
                break
            if line is None:
                break
            line = line.strip()
            if not line:
                continue
            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1] if len(parts) > 1 else ""
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output_func(HELP_TEXT)
                    continue
                elif cmd == "show":
                    pass
                elif cmd == "segments":
                    output_func("Segments: " + ", ".join(self.available_segments()))
                    continue
                elif cmd == "segment":
                    if not arg:
                        raise ValueError("Usage: segment <name>")
                    self.filter_by_segment(arg)
                elif cmd == "dates":
                    tokens = arg.split()
                    if len(tokens) != 2:
                        raise ValueError("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    self.filter_by_date_range(tokens[0], tokens[1])
                elif cmd == "reset":
                    self.reset_filters()
                elif cmd == "stats":
                    self.show_segment_statistics()
                    continue
                else:
                    output_func(f"Unknown command: {cmd}. Type 'help' for options.")
                    continue
                output_func(self.render_table())
            except ValueError as exc:
                output_func(f"Error: {exc}")
        output_func("Exiting.")
