"""Command-line tabular display and interactive query for processed store analytics."""

import pandas as pd


HELP_TEXT = (
    "Commands:\n"
    "  segment <name>          filter by RFM segment type (e.g. High-Value Customer)\n"
    "  segments                list available segment types\n"
    "  dates <start> <end>     filter by transaction date range (YYYY-MM-DD, inclusive)\n"
    "  clear                   remove all filters\n"
    "  show                    re-display the current filtered table\n"
    "  help                    show this help\n"
    "  quit                    exit interactive query"
)


class DataDisplay:
    """Renders processed analytics as a table and supports interactive filtering."""

    TABLE_COLUMNS = [
        ("biz_id", "Biz ID"),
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

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    def load_processed_data(self, df):
        data = pd.DataFrame() if df is None else df.copy()
        if not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            sort_cols = [c for c in ["biz_id", "trans_date", "store_id"] if c in data.columns]
            data = data.sort_values(sort_cols, kind="mergesort").reset_index(drop=True)
        self._data = data
        self.clear_filters()

    def get_segments(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        """Returns loaded rows whose segment equals the given name (case-insensitive)."""
        if self._data.empty:
            return self._data.copy()
        target = str(segment).strip().lower()
        return self._data[self._data["segment"].astype(str).str.lower() == target].reset_index(drop=True)

    def filter_by_date_range(self, start, end):
        """Returns loaded rows with trans_date between start and end (inclusive)."""
        if self._data.empty:
            return self._data.copy()
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        mask = (self._data["trans_date"] >= start_ts) & (self._data["trans_date"] <= end_ts)
        return self._data[mask].reset_index(drop=True)

    def set_segment_filter(self, segment):
        self._segment_filter = None if segment is None else str(segment)

    def set_date_range(self, start, end):
        self._date_start = None if start is None else pd.to_datetime(start)
        self._date_end = None if end is None else pd.to_datetime(end)

    def clear_filters(self):
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    def current_view(self):
        """Returns the loaded data filtered by the current segment and date range."""
        df = self._data
        if df.empty:
            return df.copy()
        if self._segment_filter:
            target = self._segment_filter.strip().lower()
            df = df[df["segment"].astype(str).str.lower() == target]
        if self._date_start is not None:
            df = df[df["trans_date"] >= self._date_start]
        if self._date_end is not None:
            df = df[df["trans_date"] <= self._date_end]
        return df.reset_index(drop=True)

    @staticmethod
    def _format_value(column, value):
        if value is None or (not isinstance(value, str) and pd.isna(value)):
            return ""
        if column == "trans_date":
            return pd.Timestamp(value).strftime("%Y-%m-%d")
        if column == "monetary":
            return f"{float(value):,.2f}"
        return str(value)

    def render_table(self, df=None):
        """Returns the formatted table text for the given frame (default: current view)."""
        if df is None:
            df = self.current_view()
        if df.empty:
            return "No records to display."

        headers = [header for _, header in self.TABLE_COLUMNS]
        rows = []
        for _, rec in df.iterrows():
            row = []
            for col, _ in self.TABLE_COLUMNS:
                row.append(self._format_value(col, rec[col]) if col in df.columns else "")
            rows.append(row)

        widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))

        def fmt(cells):
            return " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells))

        separator = "-+-".join("-" * w for w in widths)
        lines = [fmt(headers), separator]
        lines.extend(fmt(row) for row in rows)
        lines.append(f"({len(rows)} rows)")
        return "\n".join(lines)

    def render_statistics(self, stats_df):
        """Returns formatted text for segment statistics."""
        if stats_df is None or stats_df.empty:
            return "No segment statistics available."
        headers = ["Segment", "Stores", "Store Share", "Amount Share"]
        rows = []
        for _, r in stats_df.iterrows():
            rows.append([
                str(r["segment"]),
                str(int(r["store_count"])),
                f"{float(r['store_count_proportion']) * 100:.2f}%",
                f"{float(r['amount_contribution_proportion']) * 100:.2f}%",
            ])
        widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))

        def fmt(cells):
            return " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells))

        lines = [fmt(headers), "-+-".join("-" * w for w in widths)]
        lines.extend(fmt(row) for row in rows)
        return "\n".join(lines)

    def show(self, df=None):
        print(self.render_table(df))

    def interactive_query(self, input_func=input, output_func=print):
        """Interactive loop allowing segment and date-range filtering with live table updates."""
        output_func("Interactive query mode. Type 'help' for commands.")
        output_func(self.render_table())
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            line = (line or "").strip()
            if not line:
                continue

            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
            elif cmd == "segments":
                segments = self.get_segments()
                output_func("\n".join(segments) if segments else "No segments available.")
            elif cmd == "segment":
                if not arg:
                    output_func("Usage: segment <name>")
                    continue
                matches = [s for s in self.get_segments() if s.lower() == arg.lower()]
                if not matches:
                    output_func(f"Unknown segment '{arg}'. Type 'segments' to list options.")
                    continue
                self._segment_filter = matches[0]
                output_func(self.render_table())
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    start = pd.to_datetime(parts[0])
                    end = pd.to_datetime(parts[1])
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if start > end:
                    output_func("Start date must not be later than end date.")
                    continue
                self._date_start = start
                self._date_end = end
                output_func(self.render_table())
            elif cmd == "clear":
                self.clear_filters()
                output_func(self.render_table())
            elif cmd == "show":
                output_func(self.render_table())
            else:
                output_func(f"Unknown command '{cmd}'. Type 'help' for commands.")
