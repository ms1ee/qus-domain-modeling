"""Command-line display and interactive filtering of processed store analytics."""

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
REQUIRED_COLUMNS = ["store_id", "trans_date", "biz_id", "segment", "monetary", "value_tag", "detail_link"]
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

HELP_TEXT = """Commands:
  show                          show all records (clears filters)
  segments                      list RFM segment types with indexes
  stats                         store-count and amount-contribution proportions per segment
  segment <name|index>          filter by RFM segment type (e.g. "High-Value Customer")
  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range
  reset                         clear all filters
  help                          show this help
  quit                          exit"""


class DataDisplay:
    """Renders processed data as a table and supports interactive filtering."""

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # ------------------------------------------------------------------ #
    # Loading and rendering
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        self._render(self._apply_filters(), title="High-value store transactions")

    def _apply_filters(self):
        if self.data is None:
            return pd.DataFrame()
        view = self.data
        if self.segment_filter is not None:
            view = view[view["segment"] == self.segment_filter]
        if self.start_date is not None:
            view = view[view["trans_date"] >= self.start_date]
        if self.end_date is not None:
            view = view[view["trans_date"] <= self.end_date]
        return view

    def _format_table(self, df):
        if df is None or df.empty:
            return "(no records)"
        cols = [c for c in DISPLAY_COLUMNS if c in df.columns]
        view = df.sort_values(["biz_id", "trans_date"], kind="mergesort").copy()
        view["trans_date"] = view["trans_date"].dt.strftime("%Y-%m-%d")
        view["monetary"] = pd.to_numeric(view["monetary"], errors="coerce").round(2)
        view = view[cols].rename(columns=DISPLAY_HEADERS)
        return view.to_string(index=False)

    def _render(self, df, title=""):
        filters = []
        if self.segment_filter is not None:
            filters.append(f"segment={self.segment_filter}")
        if self.start_date is not None or self.end_date is not None:
            start = self.start_date.strftime("%Y-%m-%d") if self.start_date is not None else "*"
            end = self.end_date.strftime("%Y-%m-%d") if self.end_date is not None else "*"
            filters.append(f"dates={start}..{end}")
        filter_text = ", ".join(filters) if filters else "none"
        print()
        print(f"== {title} | filters: {filter_text} | rows: {len(df)} ==")
        print(self._format_table(df))
        print()

    # ------------------------------------------------------------------ #
    # Filters
    # ------------------------------------------------------------------ #
    def available_segments(self):
        if self.data is None:
            return list(SEGMENT_NAMES)
        present = [s for s in SEGMENT_NAMES if s in set(self.data["segment"])]
        extra = sorted(set(self.data["segment"]) - set(SEGMENT_NAMES))
        return present + extra

    def _match_segment(self, name):
        text = str(name).strip()
        if text.isdigit():
            idx = int(text) - 1
            segments = self.available_segments()
            if 0 <= idx < len(segments):
                return segments[idx]
            return None
        for seg in SEGMENT_NAMES + self.available_segments():
            if seg.lower() == text.lower():
                return seg
        return None

    def filter_by_segment(self, segment):
        """Filter the displayed records by RFM segment type; returns the filtered rows."""
        matched = self._match_segment(segment)
        if matched is None:
            print(f"Unknown segment: {segment}. Use 'segments' to list valid types.")
            return self._apply_filters()
        self.segment_filter = matched
        view = self._apply_filters()
        self._render(view, title="Filtered by segment")
        return view

    def filter_by_date_range(self, start, end):
        """Filter records by transaction date range (inclusive); returns the filtered rows."""
        start_ts = pd.to_datetime(start, format="%Y-%m-%d", errors="coerce")
        end_ts = pd.to_datetime(end, format="%Y-%m-%d", errors="coerce")
        if pd.isna(start_ts) or pd.isna(end_ts):
            print("Dates must be in YYYY-MM-DD format.")
            return self._apply_filters()
        if start_ts > end_ts:
            print("Start date must not be later than end date.")
            return self._apply_filters()
        self.start_date = start_ts
        self.end_date = end_ts
        view = self._apply_filters()
        self._render(view, title="Filtered by date range")
        return view

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        view = self._apply_filters()
        self._render(view, title="All records")
        return view

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def segment_statistics(self):
        """Store-count proportion and transaction-amount contribution proportion per segment."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if self.data is None or self.data.empty:
            return pd.DataFrame(columns=columns)

        data = self.data
        amount_col = "amount" if "amount" in data.columns else "monetary"
        total_stores = data["store_id"].nunique()
        total_amount = pd.to_numeric(data[amount_col], errors="coerce").sum()

        rows = []
        for seg in self.available_segments():
            seg_rows = data[data["segment"] == seg]
            store_count = seg_rows["store_id"].nunique()
            amount_total = pd.to_numeric(seg_rows[amount_col], errors="coerce").sum()
            rows.append(
                {
                    "segment": seg,
                    "store_count": int(store_count),
                    "store_ratio": round(store_count / total_stores, 4) if total_stores else 0.0,
                    "amount_total": round(float(amount_total), 2),
                    "amount_ratio": round(float(amount_total / total_amount), 4) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def _print_segments(self):
        print("RFM segment types:")
        for i, seg in enumerate(self.available_segments(), start=1):
            print(f"  {i}. {seg}")
        print()

    def _print_stats(self):
        stats = self.segment_statistics()
        print()
        print("== Segment statistics ==")
        if stats.empty:
            print("(no records)")
        else:
            print(stats.to_string(index=False))
        print()

    # ------------------------------------------------------------------ #
    # Interactive session
    # ------------------------------------------------------------------ #
    def interactive_session(self, input_func=input):
        print(HELP_TEXT)
        while True:
            try:
                raw = input_func("filter> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if raw is None:
                break
            raw = raw.strip()
            if not raw:
                continue
            cmd, _, arg = raw.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP_TEXT)
            elif cmd == "show":
                self.reset_filters()
            elif cmd == "reset":
                self.reset_filters()
            elif cmd == "segments":
                self._print_segments()
            elif cmd == "stats":
                self._print_stats()
            elif cmd == "segment":
                if not arg:
                    print("Usage: segment <name|index>")
                else:
                    self.filter_by_segment(arg)
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) != 2:
                    print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                else:
                    self.filter_by_date_range(parts[0], parts[1])
            else:
                print(f"Unknown command: {cmd}. Type 'help' for the command list.")
