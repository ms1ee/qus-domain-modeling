"""Command-line tabular display and interactive query of processed results."""

import pandas as pd


TABLE_COLUMNS = [
    ("biz_id", "Business Group"),
    ("trans_date", "Transaction Date"),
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
  segments                     list RFM segment types with proportions
  segment <name>               filter by segment type (use 'all' to clear)
  dates <start> <end>          filter by transaction date range, YYYY-MM-DD (use 'all' to clear)
  show                         show current filtered table
  reset                        clear all filters
  quit                         exit"""


class DataDisplay:
    """Renders processed analytics rows as a table and supports interactive filtering."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    def load_processed_data(self, df):
        data = df.copy() if df is not None else pd.DataFrame()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data
        self.reset_filters()

    def reset_filters(self):
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    def get_segment_names(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        """Set segment filter (case-insensitive). Passing None/'all' clears it."""
        if segment is None or str(segment).strip().lower() in ("", "all", "none"):
            self._segment_filter = None
            return self.get_filtered_data()
        names = self.get_segment_names()
        matched = [n for n in names if n.lower() == str(segment).strip().lower()]
        self._segment_filter = matched[0] if matched else str(segment).strip()
        return self.get_filtered_data()

    def filter_by_date_range(self, start=None, end=None):
        """Set inclusive transaction date range. Passing None for both clears it."""
        if start is None and end is None:
            self._date_start = None
            self._date_end = None
            return self.get_filtered_data()
        self._date_start = pd.to_datetime(start) if start is not None else None
        self._date_end = pd.to_datetime(end) if end is not None else None
        return self.get_filtered_data()

    def get_filtered_data(self):
        df = self._data
        if df.empty:
            return df.copy()
        if self._segment_filter is not None and "segment" in df.columns:
            df = df[df["segment"] == self._segment_filter]
        if self._date_start is not None and "trans_date" in df.columns:
            df = df[df["trans_date"] >= self._date_start]
        if self._date_end is not None and "trans_date" in df.columns:
            df = df[df["trans_date"] <= self._date_end]
        return df.copy()

    def build_table(self, df=None):
        """Return a display-ready table with the required columns, ordered by biz_id and date."""
        data = self.get_filtered_data() if df is None else df.copy()
        columns = [c for c, _ in TABLE_COLUMNS if c in data.columns]
        if data.empty:
            return pd.DataFrame(columns=[label for c, label in TABLE_COLUMNS if c in columns])
        table = data[columns].copy()
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in table.columns]
        if sort_cols:
            table = table.sort_values(sort_cols, kind="mergesort")
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        labels = {c: label for c, label in TABLE_COLUMNS}
        table = table.rename(columns=labels).reset_index(drop=True)
        return table

    def render_table(self, df=None):
        table = self.build_table(df)
        filters = []
        if self._segment_filter is not None:
            filters.append(f"segment={self._segment_filter}")
        if self._date_start is not None:
            filters.append(f"from={self._date_start.strftime('%Y-%m-%d')}")
        if self._date_end is not None:
            filters.append(f"to={self._date_end.strftime('%Y-%m-%d')}")
        filter_text = ", ".join(filters) if filters else "none"
        header = f"Records: {len(table)} | Active filters: {filter_text}"
        if table.empty:
            return f"{header}\nNo records match the current filters."
        return f"{header}\n{table.to_string(index=False)}"

    def render_segment_stats(self, stats_df):
        if stats_df is None or stats_df.empty:
            return "No segment statistics available."
        view = stats_df.copy()
        view["store_count_proportion"] = (view["store_count_proportion"] * 100).round(2).astype(str) + "%"
        view["amount_contribution_proportion"] = (
            view["amount_contribution_proportion"] * 100
        ).round(2).astype(str) + "%"
        view["amount_total"] = view["amount_total"].round(2)
        return view.to_string(index=False)

    def run_interactive(self, stats_df=None, input_func=input, output=print):
        """Interactive query loop: filter by segment or date range, showing updated tables."""
        output(HELP_TEXT)
        output(self.render_table())
        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                output("")
                break
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()
            args = parts[1:]

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output(HELP_TEXT)
            elif cmd == "segments":
                output(self.render_segment_stats(stats_df))
                output("Available segments: " + ", ".join(self.get_segment_names()))
            elif cmd == "segment":
                name = " ".join(args)
                if not name:
                    output("Usage: segment <name>  (use 'segment all' to clear)")
                    continue
                self.filter_by_segment(name)
                output(self.render_table())
            elif cmd == "dates":
                if len(args) == 1 and args[0].lower() == "all":
                    self.filter_by_date_range(None, None)
                elif len(args) == 2:
                    start = pd.to_datetime(args[0], errors="coerce")
                    end = pd.to_datetime(args[1], errors="coerce")
                    if pd.isna(start) or pd.isna(end):
                        output("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    self.filter_by_date_range(start, end)
                else:
                    output("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates all")
                    continue
                output(self.render_table())
            elif cmd == "show":
                output(self.render_table())
            elif cmd == "reset":
                self.reset_filters()
                output(self.render_table())
            else:
                output(f"Unknown command: {cmd}. Type 'help' for options.")
        return None
