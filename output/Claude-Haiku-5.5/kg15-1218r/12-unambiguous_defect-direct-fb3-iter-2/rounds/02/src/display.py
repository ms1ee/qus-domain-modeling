"""Command-line result display, drill-down links and interactive filtering."""

import pandas as pd

from data_processor import compute_segment_statistics

DISPLAY_COLUMNS = [
    ("biz_id", "biz_id"),
    ("trans_date", "trans_date"),
    ("store_id", "store_id"),
    ("brand_name", "brand_name"),
    ("org_path", "org_path"),
    ("private_domain_type", "private_domain_type"),
    ("segment", "rfm_segment"),
    ("monetary", "avg_monthly_amount"),
    ("value_tag", "value_tag"),
    ("detail_link", "Data Detail Link"),
]

HELP_TEXT = """Commands:
  show                    - print the current filtered table
  segments                - list the RFM segment types
  segment <name>          - filter by segment type (no name clears the filter)
  dates <start> <end>     - filter by trans_date range, YYYY-MM-DD, inclusive
  dates clear             - clear the date filter
  stats                   - segment store-count and amount proportions
  reset                   - clear all filters
  help                    - show this help
  quit                    - exit"""


class DataDisplay:
    """Holds processed transactions and renders filtered tables."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        data = df.copy() if df is not None else pd.DataFrame()
        if not data.empty and "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self._data = data
        self.reset_filters()

    def get_segment_names(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    def filter_by_segment(self, segment):
        self._segment = segment if segment else None
        return self.current_view()

    def filter_by_date_range(self, start, end):
        start_ts = pd.to_datetime(start).normalize() if start else None
        end_ts = pd.to_datetime(end).normalize() if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date is after end date")
        self._start = start_ts
        self._end = end_ts
        return self.current_view()

    def current_view(self):
        df = self._data
        if df.empty:
            return df
        mask = pd.Series(True, index=df.index)
        if self._segment:
            mask &= df["segment"].astype(str).str.lower() == self._segment.lower()
        if self._start is not None or self._end is not None:
            dates = pd.to_datetime(df["trans_date"]).dt.normalize()
            if self._start is not None:
                mask &= dates >= self._start
            if self._end is not None:
                mask &= dates <= self._end
        return df[mask]

    def get_display_table(self, df=None):
        src = self.current_view() if df is None else df
        labels = [label for _, label in DISPLAY_COLUMNS]
        if src is None or src.empty:
            return pd.DataFrame(columns=labels)
        out = pd.DataFrame(index=range(len(src)))
        for src_col, label in DISPLAY_COLUMNS:
            if src_col == "trans_date":
                out[label] = pd.to_datetime(src[src_col]).dt.strftime("%Y-%m-%d").to_numpy()
            elif src_col == "monetary":
                out[label] = src[src_col].astype(float).round(2).to_numpy()
            else:
                out[label] = src[src_col].to_numpy()
        return out

    def render_table(self, df=None):
        view = self.get_display_table(df)
        if view.empty:
            return "No records match the current filters."
        return view.to_string(index=False)

    def render_stats(self):
        stats = compute_segment_statistics(self._data)
        if stats.empty:
            return "No segment statistics available."
        return stats.to_string(index=False)

    def _match_segment(self, name):
        for seg in self.get_segment_names():
            if seg.lower() == name.strip().lower():
                return seg
        return None

    def run_interactive(self, input_func=input, output_func=print):
        if self._data.empty:
            output_func("No processed data to display.")
            return
        output_func(
            f"Loaded {len(self._data)} transactions across {self._data['store_id'].nunique()} stores."
        )
        output_func(self.render_table())
        output_func(HELP_TEXT)
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            parts = line.strip().split(maxsplit=1)
            if not parts:
                continue
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
            elif cmd == "show":
                output_func(self.render_table())
            elif cmd == "segments":
                names = self.get_segment_names()
                output_func("\n".join(names) if names else "No segments available.")
            elif cmd == "segment":
                if not arg:
                    self.filter_by_segment(None)
                else:
                    match = self._match_segment(arg)
                    if match is None:
                        output_func(f"Unknown segment '{arg}'. Use 'segments' to list valid names.")
                        continue
                    self.filter_by_segment(match)
                output_func(self.render_table())
            elif cmd == "dates":
                args = arg.split()
                if not args or args[0].lower() == "clear":
                    self.filter_by_date_range(None, None)
                elif len(args) == 2:
                    try:
                        self.filter_by_date_range(args[0], args[1])
                    except (ValueError, TypeError) as exc:
                        output_func(f"Invalid date range: {exc}. Use YYYY-MM-DD dates.")
                        continue
                else:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates clear")
                    continue
                output_func(self.render_table())
            elif cmd == "stats":
                output_func(self.render_stats())
            elif cmd == "reset":
                self.reset_filters()
                output_func(self.render_table())
            else:
                output_func(f"Unknown command '{cmd}'. Type 'help' for the command list.")
