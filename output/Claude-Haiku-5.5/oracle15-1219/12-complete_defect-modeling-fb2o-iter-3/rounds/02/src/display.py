"""Command-line display and interactive querying of processed store data."""

import pandas as pd

TABLE_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "avg_monthly_amount",
    "value_tag",
    "detail_link",
]

HELP_TEXT = """Commands:
  show                      display the table with current filters
  segments                  display segment statistics (store and amount proportions)
  segment <name>            filter by segment type, e.g. segment High-Value Customer
  segment                   clear the segment filter
  dates <start> <end>       filter by transaction date range (YYYY-MM-DD)
  reset                     clear all filters
  help                      show this help
  quit                      exit
"""


class DataDisplay:
    """Shows processed data in tabular form and supports interactive filtering."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    # ------------------------------------------------------------------
    # Loading and filtering
    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        data = df.copy() if df is not None else pd.DataFrame()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data.reset_index(drop=True)
        self.reset_filters()

    def filter_by_segment(self, segment_name):
        """Set the segment filter (None or empty clears it) and return filtered rows."""
        if segment_name is None or not str(segment_name).strip():
            self._segment_filter = None
        else:
            self._segment_filter = str(segment_name).strip()
        return self.filtered_data()

    def filter_by_date_range(self, start, end):
        """Set the date range filter and return filtered rows."""
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        self._date_start = start_ts.normalize()
        self._date_end = end_ts.normalize()
        return self.filtered_data()

    def reset_filters(self):
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    def filtered_data(self):
        df = self._data
        if df.empty:
            return df.copy()

        mask = pd.Series(True, index=df.index)
        if self._segment_filter is not None and "segment" in df.columns:
            target = self._segment_filter.lower()
            mask &= df["segment"].astype(str).str.strip().str.lower() == target
        if self._date_start is not None and "trans_date" in df.columns:
            mask &= df["trans_date"] >= self._date_start
            mask &= df["trans_date"] <= self._date_end + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
        return df[mask].copy()

    # ------------------------------------------------------------------
    # Formatting
    # ------------------------------------------------------------------
    def format_table(self, df):
        if df is None or df.empty:
            return "No records match the current filters."

        view = df.sort_values(["biz_id", "trans_date", "store_id"]).copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["avg_monthly_amount"] = view["monetary"].map(lambda v: f"{float(v):,.2f}")
        view["brand_name"] = view["brand_name"].fillna("Unknown Brand")
        view = view[TABLE_COLUMNS]
        return view.to_string(index=False)

    def segment_statistics(self, df=None):
        """Store count and amount contribution proportions per segment type."""
        source = self._data if df is None else df
        columns = ["segment", "store_count", "store_proportion", "amount_contribution_proportion"]
        if source is None or source.empty:
            return pd.DataFrame(columns=columns)

        store_seg = source.drop_duplicates("store_id")[["store_id", "segment"]]
        total_stores = len(store_seg)
        store_counts = store_seg.groupby("segment").size()

        total_amount = float(pd.to_numeric(source["amount"], errors="coerce").sum())
        amount_by_seg = source.assign(
            amount=pd.to_numeric(source["amount"], errors="coerce")
        ).groupby("segment")["amount"].sum()

        stats = pd.DataFrame(
            {
                "store_count": store_counts,
                "store_proportion": store_counts / total_stores if total_stores else 0.0,
                "amount_contribution_proportion": (
                    amount_by_seg / total_amount if total_amount else 0.0
                ),
            }
        )
        stats = stats.reset_index()
        stats["store_proportion"] = stats["store_proportion"].round(4)
        stats["amount_contribution_proportion"] = stats["amount_contribution_proportion"].round(4)
        return stats[columns]

    # ------------------------------------------------------------------
    # Output
    # ------------------------------------------------------------------
    def _describe_filters(self):
        parts = []
        parts.append(f"segment={self._segment_filter}" if self._segment_filter else "segment=ALL")
        if self._date_start is not None:
            parts.append(
                f"dates={self._date_start.strftime('%Y-%m-%d')}..{self._date_end.strftime('%Y-%m-%d')}"
            )
        else:
            parts.append("dates=ALL")
        return ", ".join(parts)

    def print_table(self):
        filtered = self.filtered_data()
        print(f"\nFilters: {self._describe_filters()} | rows: {len(filtered)}")
        print(self.format_table(filtered))

    def print_segment_statistics(self):
        stats = self.segment_statistics()
        print("\nSegment statistics (all loaded data):")
        if stats.empty:
            print("No segment data available.")
            return
        print(stats.to_string(index=False))

    def run_interactive(self):
        print(HELP_TEXT)
        self.print_table()

        known_segments = []
        if not self._data.empty and "segment" in self._data.columns:
            known_segments = sorted(self._data["segment"].dropna().astype(str).unique().tolist())

        while True:
            try:
                line = input("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break

            parts = line.strip().split()
            if not parts:
                continue

            cmd = parts[0].lower()
            args = parts[1:]

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(HELP_TEXT)
            elif cmd == "show":
                self.print_table()
            elif cmd == "segments":
                self.print_segment_statistics()
            elif cmd == "segment":
                name = " ".join(args)
                if not name:
                    self.filter_by_segment(None)
                else:
                    self.filter_by_segment(name)
                    if known_segments and name.lower() not in [s.lower() for s in known_segments]:
                        print(f"Warning: segment '{name}' not found. Known segments: {', '.join(known_segments)}")
                self.print_table()
            elif cmd == "dates":
                if len(args) != 2:
                    print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    self.filter_by_date_range(args[0], args[1])
                except ValueError as exc:
                    print(f"Invalid date range: {exc}")
                    continue
                self.print_table()
            elif cmd == "reset":
                self.reset_filters()
                self.print_table()
            else:
                print(f"Unknown command: {cmd}. Type 'help' for the command list.")
