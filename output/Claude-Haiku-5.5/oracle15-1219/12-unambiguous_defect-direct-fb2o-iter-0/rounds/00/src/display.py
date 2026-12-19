"""Command-line tabular display and interactive query for processed store data."""

import pandas as pd

SEGMENT_NAMES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

REQUIRED_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag",
    "detail_link", "amount",
]

# (source column, header shown to the user); detail link is last.
DISPLAY_FIELDS = [
    ("biz_id", "Business Group"),
    ("trans_date", "Transaction Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Structure"),
    ("private_domain_type", "Private Domain"),
    ("segment", "RFM Segment"),
    ("monetary", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("detail_link", "Data Detail Link"),
]

HELP_TEXT = """Commands:
  show                          - show the current filtered table
  segments                      - show segment statistics
  segment <name>                - filter by RFM segment (e.g. segment High-Value Customer)
  segment clear                 - remove segment filter
  date <YYYY-MM-DD> <YYYY-MM-DD> - filter transaction date range (inclusive)
  date clear                    - remove date filter
  reset                         - remove all filters
  help                          - show this help
  quit                          - exit"""


class DataDisplay:
    """Displays processed store analytics and supports interactive filtering."""

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.date_range = None

    def load_processed_data(self, df):
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        d = df.copy()
        d["trans_date"] = pd.to_datetime(d["trans_date"])
        self.data = d
        self.segment_filter = None
        self.date_range = None

    def _ensure_loaded(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    def available_segments(self):
        self._ensure_loaded()
        present = [s for s in self.data["segment"].dropna().unique()]
        ordered = [s for s in SEGMENT_NAMES if s in present]
        return ordered + sorted(s for s in present if s not in SEGMENT_NAMES)

    def filter_by_segment(self, segment, df=None):
        d = self._source(df)
        if segment is None:
            return d
        return d[d["segment"].str.lower() == str(segment).strip().lower()]

    def filter_by_date_range(self, start, end, df=None):
        d = self._source(df)
        start = pd.Timestamp(start).normalize()
        end = pd.Timestamp(end).normalize()
        dates = pd.to_datetime(d["trans_date"]).dt.normalize()
        return d[(dates >= start) & (dates <= end)]

    def _source(self, df=None):
        if df is not None:
            return df
        self._ensure_loaded()
        return self.data

    def current_view(self):
        """Apply the active segment and date filters to the loaded data."""
        self._ensure_loaded()
        view = self.data
        if self.segment_filter is not None:
            view = self.filter_by_segment(self.segment_filter, view)
        if self.date_range is not None:
            view = self.filter_by_date_range(self.date_range[0], self.date_range[1], view)
        return view

    def build_table(self, df=None):
        d = self._source(df)
        d = d.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        table = pd.DataFrame(index=range(len(d)))
        for src, header in DISPLAY_FIELDS:
            if src == "trans_date":
                values = pd.to_datetime(d[src]).dt.strftime("%Y-%m-%d").to_numpy()
            elif src == "monetary":
                values = d[src].astype(float).round(2).to_numpy()
            else:
                values = d[src].to_numpy()
            table[header] = values
        return table

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def print_table(self, df=None):
        print(self.render_table(df))

    def segment_statistics(self, df=None):
        d = self._source(df)
        cols = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if d.empty:
            return pd.DataFrame(columns=cols)
        total_stores = d["store_id"].nunique()
        total_amount = float(d["amount"].sum())
        stats = d.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = (
            stats["amount_total"] / total_amount if total_amount > 0 else 0.0
        )
        stats["amount_total"] = stats["amount_total"].round(2)
        stats["store_ratio"] = stats["store_ratio"].round(4)
        stats["amount_ratio"] = stats["amount_ratio"].round(4)
        return stats.sort_values("amount_total", ascending=False)[cols].reset_index(drop=True)

    def render_segment_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No segment statistics available."
        return stats.to_string(index=False)

    def _parse_date(self, text):
        return pd.to_datetime(text, format="%Y-%m-%d")

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop; the table refreshes after every filter change."""
        self._ensure_loaded()
        output_func(HELP_TEXT)
        self._print_current(output_func)
        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("\nExit.")
                break
            if not line:
                continue
            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                output_func("Exit.")
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
                continue
            elif cmd == "segments":
                output_func(self.render_segment_statistics(self.current_view()))
                continue
            elif cmd == "segment":
                if arg.lower() in ("", "clear"):
                    self.segment_filter = None
                    output_func("Segment filter cleared.")
                else:
                    matches = [s for s in self.available_segments()
                               if s.lower() == arg.lower()]
                    if not matches:
                        output_func(f"Unknown segment '{arg}'. Available: "
                                    + ", ".join(self.available_segments()))
                        continue
                    self.segment_filter = matches[0]
                    output_func(f"Segment filter set to '{matches[0]}'.")
            elif cmd == "date":
                parts = arg.split()
                if arg.lower() in ("", "clear"):
                    self.date_range = None
                    output_func("Date filter cleared.")
                elif len(parts) == 2:
                    try:
                        start = self._parse_date(parts[0])
                        end = self._parse_date(parts[1])
                    except (ValueError, TypeError):
                        output_func("Dates must use the format YYYY-MM-DD.")
                        continue
                    if start > end:
                        output_func("Start date must not be later than end date.")
                        continue
                    self.date_range = (start, end)
                    output_func(f"Date filter set to {parts[0]} .. {parts[1]}.")
                else:
                    output_func("Usage: date <YYYY-MM-DD> <YYYY-MM-DD> | date clear")
                    continue
            elif cmd == "reset":
                self.segment_filter = None
                self.date_range = None
                output_func("All filters cleared.")
            elif cmd == "show":
                pass
            else:
                output_func(f"Unknown command '{cmd}'. Type 'help' for usage.")
                continue
            self._print_current(output_func)

    def _print_current(self, output_func=print):
        view = self.current_view()
        output_func(f"Records: {len(view)} | Segment filter: "
                    f"{self.segment_filter or 'none'} | Date filter: "
                    f"{self._date_text()}")
        output_func(self.render_table(view))

    def _date_text(self):
        if self.date_range is None:
            return "none"
        return (f"{self.date_range[0].strftime('%Y-%m-%d')} .. "
                f"{self.date_range[1].strftime('%Y-%m-%d')}")
