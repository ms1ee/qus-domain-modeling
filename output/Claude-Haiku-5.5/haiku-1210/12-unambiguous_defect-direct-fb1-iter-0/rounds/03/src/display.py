"""Command-line tabular display and interactive query of processed store data."""

import pandas as pd

DISPLAY_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
]

DISPLAY_RENAME = {
    "biz_id": "Business Group",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Structure",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

HELP_TEXT = """Commands:
  show                      Show the current filtered table
  seg                       List segment types
  seg <number|name>         Filter by segment type (seg 0 clears the segment filter)
  date <start> <end>        Filter by transaction date range, YYYY-MM-DD (use '-' for open bound)
  date clear                Clear the date filter
  clear                     Clear all filters
  help                      Show this help
  quit                      Exit
"""


class DataDisplay:
    """Displays processed high-value store analytics and supports interactive filtering."""

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
            data = data.sort_values(sort_cols).reset_index(drop=True)
        else:
            data = data.reset_index(drop=True)
        self.data = data
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def _check_loaded(self):
        if self.data is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    def segment_types(self):
        self._check_loaded()
        if "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        self.segment_filter = segment if segment else None
        return self.get_filtered_data()

    def filter_by_date_range(self, start=None, end=None):
        self.start_date = pd.Timestamp(start) if start else None
        self.end_date = pd.Timestamp(end) if end else None
        return self.get_filtered_data()

    def clear_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        return self.get_filtered_data()

    def get_filtered_data(self):
        self._check_loaded()
        df = self.data
        if self.segment_filter and "segment" in df.columns:
            df = df[df["segment"] == self.segment_filter]
        if "trans_date" in df.columns:
            if self.start_date is not None:
                df = df[df["trans_date"] >= self.start_date]
            if self.end_date is not None:
                df = df[df["trans_date"] < self.end_date + pd.Timedelta(days=1)]
        return df.reset_index(drop=True)

    def build_table(self, df=None):
        self._check_loaded()
        df = self.get_filtered_data() if df is None else df
        cols = [c for c in DISPLAY_COLUMNS if c in df.columns]
        table = df[cols].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        return table.rename(columns=DISPLAY_RENAME)

    def render(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def show(self, df=None, output_func=print):
        status = []
        if self.segment_filter:
            status.append(f"segment={self.segment_filter}")
        if self.start_date is not None:
            status.append(f"start={self.start_date:%Y-%m-%d}")
        if self.end_date is not None:
            status.append(f"end={self.end_date:%Y-%m-%d}")
        if status:
            output_func("Filters: " + ", ".join(status))
        output_func(self.render(df))

    def _resolve_segment(self, token):
        types = self.segment_types()
        if token.isdigit():
            idx = int(token)
            if idx == 0:
                return None
            if 1 <= idx <= len(types):
                return types[idx - 1]
            raise ValueError(f"Segment number out of range: {idx}")
        for t in types:
            if t.lower() == token.lower():
                return t
        raise ValueError(f"Unknown segment: {token}")

    def run_interactive(self, input_func=input, output_func=print):
        self._check_loaded()
        output_func("Interactive query. Type 'help' for commands.")
        self.show(output_func=output_func)
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            parts = line.strip().split()
            if not parts:
                continue
            cmd = parts[0].lower()
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output_func(HELP_TEXT)
                    continue
                elif cmd == "show":
                    pass
                elif cmd == "seg":
                    if len(parts) == 1:
                        for i, t in enumerate(self.segment_types(), start=1):
                            output_func(f"  {i}. {t}")
                        continue
                    self.segment_filter = self._resolve_segment(" ".join(parts[1:]))
                elif cmd == "date":
                    if len(parts) == 2 and parts[1].lower() == "clear":
                        self.start_date = None
                        self.end_date = None
                    elif len(parts) == 3:
                        start = None if parts[1] == "-" else parts[1]
                        end = None if parts[2] == "-" else parts[2]
                        for val in (start, end):
                            if val is not None:
                                pd.to_datetime(val, format="%Y-%m-%d")
                        self.filter_by_date_range(start, end)
                    else:
                        raise ValueError("Usage: date <start> <end> | date clear")
                elif cmd == "clear":
                    self.clear_filters()
                else:
                    output_func(f"Unknown command: {cmd}. Type 'help'.")
                    continue
            except ValueError as exc:
                output_func(f"Error: {exc}")
                continue
            self.show(output_func=output_func)
