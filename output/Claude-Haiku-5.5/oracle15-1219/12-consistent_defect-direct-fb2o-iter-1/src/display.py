"""Command-line tabular display and interactive query for processed store data."""

import pandas as pd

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
  all                          show all records
  segments                     list segment types with store counts
  segment <name>               filter by RFM segment type, e.g. segment High-Value Customer
  dates <start> <end>          filter by transaction date range (YYYY-MM-DD, inclusive)
  quit | exit | q              leave the interactive query"""


class DataDisplay:
    """Formats processed data as tables and supports interactive filtering."""

    def __init__(self):
        self.data = pd.DataFrame()

    def load_processed_data(self, df):
        if df is None:
            self.data = pd.DataFrame()
            return
        self.data = df.copy()
        if "trans_date" in self.data.columns:
            self.data["trans_date"] = pd.to_datetime(self.data["trans_date"], errors="coerce")

    def format_table(self, df=None):
        source = self.data if df is None else df
        if source is None or source.empty:
            return "No matching records."

        view = source.copy()
        if "trans_date" in view.columns:
            view["trans_date"] = pd.to_datetime(view["trans_date"], errors="coerce")
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in view.columns]
        if sort_cols:
            view = view.sort_values(sort_cols)

        headers = []
        columns = []
        for col, header in DISPLAY_COLUMNS:
            if col not in view.columns:
                continue
            values = view[col]
            if col == "trans_date":
                values = values.dt.strftime("%Y-%m-%d")
            elif col == "monetary":
                values = values.map(lambda v: "" if pd.isna(v) else f"{float(v):,.2f}")
            headers.append(header)
            columns.append(values.fillna("").astype(str).tolist())

        rows = list(zip(*columns))
        widths = [
            max([len(h)] + [len(row[i]) for row in rows]) for i, h in enumerate(headers)
        ]
        header_line = " | ".join(h.ljust(w) for h, w in zip(headers, widths))
        separator = "-+-".join("-" * w for w in widths)
        lines = [header_line, separator]
        for row in rows:
            lines.append(" | ".join(v.ljust(w) for v, w in zip(row, widths)))
        return "\n".join(lines)

    def print_table(self, df=None):
        print(self.format_table(df))

    def filter_by_segment(self, segment):
        if self.data.empty or "segment" not in self.data.columns:
            return pd.DataFrame()
        target = str(segment).strip().lower()
        mask = self.data["segment"].astype(str).str.lower() == target
        return self.data[mask].reset_index(drop=True)

    def filter_by_date_range(self, start, end):
        if self.data.empty or "trans_date" not in self.data.columns:
            return pd.DataFrame()
        start_ts = pd.to_datetime(start, errors="coerce")
        end_ts = pd.to_datetime(end, errors="coerce")
        if pd.isna(start_ts) or pd.isna(end_ts):
            raise ValueError("dates must be in YYYY-MM-DD format")
        if start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        dates = pd.to_datetime(self.data["trans_date"], errors="coerce")
        mask = (dates >= start_ts) & (dates <= end_ts)
        return self.data[mask].reset_index(drop=True)

    def _segment_list(self):
        if self.data.empty or "segment" not in self.data.columns:
            return "No segment data available."
        stores = self.data.drop_duplicates(subset=["store_id"])
        counts = stores["segment"].value_counts()
        lines = ["Segment types (store count):"]
        for name, count in counts.items():
            lines.append(f"  {name}: {count}")
        return "\n".join(lines)

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop; filtered results are re-rendered after each command."""
        output_func(HELP_TEXT)
        current = self.data
        output_func(self.format_table(current))

        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if not line:
                continue

            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output_func(HELP_TEXT)
                elif cmd == "all":
                    current = self.data
                    output_func(self.format_table(current))
                elif cmd == "segments":
                    output_func(self._segment_list())
                elif cmd == "segment":
                    if not arg:
                        output_func("Usage: segment <segment name>")
                        continue
                    current = self.filter_by_segment(arg)
                    output_func(f"Segment filter '{arg}': {len(current)} row(s)")
                    output_func(self.format_table(current))
                elif cmd == "dates":
                    date_parts = arg.split()
                    if len(date_parts) != 2:
                        output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                        continue
                    current = self.filter_by_date_range(date_parts[0], date_parts[1])
                    output_func(
                        f"Date filter {date_parts[0]} to {date_parts[1]}: {len(current)} row(s)"
                    )
                    output_func(self.format_table(current))
                else:
                    output_func(f"Unknown command: {cmd}. Type 'help' for options.")
            except ValueError as exc:
                output_func(f"Error: {exc}")
