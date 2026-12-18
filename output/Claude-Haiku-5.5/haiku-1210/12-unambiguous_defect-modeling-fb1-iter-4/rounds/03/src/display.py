"""Command-line display, filtering, statistics and detail links."""

import pandas as pd

DISPLAY_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "monetary",
    "value_tag",
    "detail_link",
]
DISPLAY_HEADERS = {
    "biz_id": "biz_id",
    "trans_date": "trans_date",
    "store_id": "store_id",
    "brand_name": "brand_name",
    "org_path": "org_path",
    "private_domain_type": "private_domain_type",
    "segment": "rfm_segment",
    "monetary": "avg_monthly_amount",
    "value_tag": "value_tag",
    "detail_link": "Data Detail Link",
}
STAT_COLUMNS = [
    "segment",
    "store_count",
    "store_count_proportion",
    "amount_total",
    "amount_contribution_proportion",
]

HELP_TEXT = """Commands:
  list                       show the table with current filters
  segment <name>             filter by RFM segment (e.g. High-Value Customer)
  segment all                clear the segment filter
  segments                   list available segment types
  dates <start> <end>        filter by trans_date range (YYYY-MM-DD, inclusive)
  stats                      segment store-count and amount-contribution statistics
  reset                      clear all filters
  help                       show this help
  quit                       exit"""


class DataDisplay:
    """Displays processed store-transaction data with interactive filtering."""

    def __init__(self):
        self.processed_df = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        if df is None:
            df = pd.DataFrame()
        self.processed_df = df.copy()
        if "trans_date" in self.processed_df.columns:
            self.processed_df["trans_date"] = pd.to_datetime(
                self.processed_df["trans_date"], errors="coerce"
            )
        self.reset_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def filter_by_segment(self, segment):
        """Set the segment filter (case-insensitive exact match); None clears it."""
        if segment is None or str(segment).strip() == "" or str(segment).strip().lower() == "all":
            self.segment_filter = None
        else:
            self.segment_filter = str(segment).strip()
        return self.get_filtered_data()

    def filter_by_date_range(self, start=None, end=None):
        """Set the trans_date range (inclusive). Raises ValueError on bad input."""
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date is later than end date")
        self.start_date = start_ts
        self.end_date = end_ts
        return self.get_filtered_data()

    def get_filtered_data(self):
        df = self.processed_df
        if df.empty:
            return df.copy()

        mask = pd.Series(True, index=df.index)
        if self.segment_filter:
            mask &= df["segment"].astype(str).str.lower() == self.segment_filter.lower()
        if self.start_date is not None:
            mask &= df["trans_date"] >= self.start_date
        if self.end_date is not None:
            mask &= df["trans_date"] < self.end_date + pd.Timedelta(days=1)
        return df[mask].copy()

    def build_table(self, df=None):
        """Table rows organized by biz_id and trans_date; detail link as last column."""
        if df is None:
            df = self.get_filtered_data()
        headers = [DISPLAY_HEADERS[c] for c in DISPLAY_COLUMNS]
        if df.empty:
            return pd.DataFrame(columns=headers)

        table = df[DISPLAY_COLUMNS].copy()
        table = table.sort_values(["biz_id", "trans_date"], kind="mergesort")
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns=DISPLAY_HEADERS)
        return table.reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def segment_statistics(self, df=None):
        """Store-count and amount-contribution proportions per segment."""
        if df is None:
            df = self.processed_df
        if df.empty:
            return pd.DataFrame(columns=STAT_COLUMNS)

        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        rows = []
        for segment, group in df.groupby("segment"):
            stores = group["store_id"].nunique()
            amount = float(group["amount"].sum())
            rows.append(
                {
                    "segment": segment,
                    "store_count": int(stores),
                    "store_count_proportion": stores / total_stores if total_stores else 0.0,
                    "amount_total": round(amount, 2),
                    "amount_contribution_proportion": (
                        amount / total_amount if total_amount else 0.0
                    ),
                }
            )
        result = pd.DataFrame(rows, columns=STAT_COLUMNS)
        return result.sort_values("store_count", ascending=False).reset_index(drop=True)

    def render_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No segment statistics available."
        show = stats.copy()
        show["store_count_proportion"] = (show["store_count_proportion"] * 100).round(2).astype(str) + "%"
        show["amount_contribution_proportion"] = (
            (show["amount_contribution_proportion"] * 100).round(2).astype(str) + "%"
        )
        return show.to_string(index=False)

    def _status_line(self):
        parts = [f"segment={self.segment_filter or 'all'}"]
        if self.start_date is not None or self.end_date is not None:
            start = self.start_date.strftime("%Y-%m-%d") if self.start_date is not None else "*"
            end = self.end_date.strftime("%Y-%m-%d") if self.end_date is not None else "*"
            parts.append(f"dates={start}..{end}")
        else:
            parts.append("dates=all")
        return "Filters: " + ", ".join(parts)

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop; each command re-renders the filtered table."""
        out = output_func
        out(HELP_TEXT)
        out(self._status_line())
        out(self.render_table())

        while True:
            try:
                raw = input_func("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                out("\nExiting.")
                break

            parts = raw.strip().split(maxsplit=1)
            if not parts:
                continue
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                out(HELP_TEXT)
            elif cmd == "list":
                out(self._status_line())
                out(self.render_table())
            elif cmd == "segment":
                if not arg:
                    out("Usage: segment <name>")
                    continue
                self.filter_by_segment(arg)
                out(self._status_line())
                out(self.render_table())
            elif cmd == "segments":
                if self.processed_df.empty:
                    out("No data loaded.")
                else:
                    for name in sorted(self.processed_df["segment"].dropna().unique()):
                        out(f"  - {name}")
            elif cmd == "dates":
                args = arg.split()
                if len(args) != 2:
                    out("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    self.filter_by_date_range(args[0], args[1])
                except (ValueError, TypeError) as exc:
                    out(f"Invalid date range: {exc}")
                    continue
                out(self._status_line())
                out(self.render_table())
            elif cmd == "stats":
                out(self.render_statistics())
            elif cmd == "reset":
                self.reset_filters()
                out(self._status_line())
                out(self.render_table())
            else:
                out(f"Unknown command: {cmd}. Type 'help' for the command list.")
