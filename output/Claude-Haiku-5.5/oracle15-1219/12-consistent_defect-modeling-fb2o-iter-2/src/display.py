"""Command-line tabular display and interactive query handling."""

import pandas as pd

TABLE_COLUMNS = [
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
  help                      show this help
  show                      show the current table
  segments                  list available segment types
  segment <name>            filter by segment type (use 'segment all' to clear)
  dates <start> <end>       filter by trans_date range, e.g. dates 2024-01-01 2024-06-30
  reset                     clear all filters
  stats                     show segment statistics
  quit                      exit"""


class DataDisplay:
    """Holds processed data, applies interactive filters and renders tables."""

    def __init__(self):
        self.data = None
        self.filtered = None
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    def load_processed_data(self, df):
        self.data = df.copy() if df is not None else pd.DataFrame()
        self.segment_filter = None
        self.date_start = None
        self.date_end = None
        self._apply_filters()

    def get_segment_types(self):
        if self.data is None or self.data.empty or "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().astype(str).unique().tolist())

    def _apply_filters(self):
        if self.data is None:
            self.filtered = pd.DataFrame()
            return
        df = self.data
        if self.segment_filter:
            wanted = self.segment_filter.strip().lower()
            seg = df["segment"].astype(str).str.strip().str.lower()
            df = df[seg == wanted]
        if self.date_start is not None and self.date_end is not None and "trans_date" in df.columns:
            dates = pd.to_datetime(df["trans_date"], errors="coerce")
            df = df[(dates >= self.date_start) & (dates < self.date_end)]
        self.filtered = df

    def filter_by_segment(self, segment_type):
        self.segment_filter = segment_type if segment_type else None
        self._apply_filters()
        return self.filtered

    def filter_by_date_range(self, start, end):
        start = pd.Timestamp(start).normalize()
        end = pd.Timestamp(end).normalize()
        if start > end:
            raise ValueError("start date must not be later than end date")
        self.date_start = start
        self.date_end = end + pd.Timedelta(days=1)
        self._apply_filters()
        return self.filtered

    def reset_filters(self):
        self.segment_filter = None
        self.date_start = None
        self.date_end = None
        self._apply_filters()
        return self.filtered

    def build_table(self, df=None):
        headers = [header for _, header in TABLE_COLUMNS]
        source = self.filtered if df is None else df
        if source is None:
            source = pd.DataFrame()
        t = source.reindex(columns=[src for src, _ in TABLE_COLUMNS]).copy()
        if t.empty:
            return pd.DataFrame(columns=headers)
        t = t.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        t["trans_date"] = pd.to_datetime(t["trans_date"], errors="coerce").dt.strftime("%Y-%m-%d").fillna("")
        t["monetary"] = pd.to_numeric(t["monetary"], errors="coerce").round(2)
        t = t.rename(columns=dict(TABLE_COLUMNS))
        return t[headers].reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return f"Rows: {len(table)}\n" + table.to_string(index=False)

    def render_statistics(self, stats_df):
        if stats_df is None or stats_df.empty:
            return "No segment statistics available."
        view = stats_df.copy()
        view["store_count_proportion"] = (view["store_count_proportion"] * 100).round(2).astype(str) + "%"
        view["amount_contribution_proportion"] = (
            view["amount_contribution_proportion"] * 100
        ).round(2).astype(str) + "%"
        return view.to_string(index=False)

    def run_interactive(self, input_func=input, output_func=print, stats_provider=None):
        out = output_func
        out(HELP_TEXT)
        out(self.render_table())
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                out("")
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
                out(HELP_TEXT)
            elif cmd == "show":
                out(self.render_table())
            elif cmd == "segments":
                types = self.get_segment_types()
                out("\n".join(types) if types else "No segment types available.")
            elif cmd == "segment":
                if not arg:
                    out("Usage: segment <name>")
                    continue
                if arg.lower() == "all":
                    self.filter_by_segment(None)
                else:
                    self.filter_by_segment(arg)
                out(self.render_table())
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) != 2:
                    out("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    start = pd.to_datetime(parts[0])
                    end = pd.to_datetime(parts[1])
                    self.filter_by_date_range(start, end)
                except (ValueError, TypeError) as exc:
                    out(f"Invalid date range: {exc}")
                    continue
                out(self.render_table())
            elif cmd == "reset":
                self.reset_filters()
                out(self.render_table())
            elif cmd == "stats":
                if stats_provider is None:
                    out("Statistics are not available.")
                else:
                    out(self.render_statistics(stats_provider()))
            else:
                out(f"Unknown command: {cmd}. Type 'help' for the command list.")
