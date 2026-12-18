"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd

SEGMENT_TYPES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

# Raw column -> display header. The detail link column is always last.
DISPLAY_SPEC = [
    ("biz_id", "Business Group"),
    ("trans_date", "Transaction Date"),
    ("store_key", "Store Key"),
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
  segment <name>            filter by RFM segment type (use 'all' to clear)
  dates <start> <end>       filter by transaction date range (YYYY-MM-DD)
  reset                     clear all filters
  show                      show the table with current filters
  segments                  show segment statistics (store and amount proportions)
  segment-types             list available segment types
  help                      show this help
  quit                      exit
"""


class DataDisplay:
    """Displays processed data as tables and supports interactive filtering."""

    def __init__(self):
        self._processed = None
        self._filtered = None
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        """Load processed data and print the table (rows ordered by biz_id and trans_date)."""
        if not isinstance(df, pd.DataFrame):
            raise TypeError("processed data must be a pandas DataFrame")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self._processed = data
        self.reset_filters()
        self.show()

    def _ensure_loaded(self):
        if self._processed is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    def _apply_filters(self):
        data = self._processed.copy()
        if self._segment:
            data = data[data["segment"].str.lower() == self._segment.lower()]
        if self._start is not None:
            data = data[data["trans_date"] >= self._start]
        if self._end is not None:
            data = data[data["trans_date"] <= self._end]
        self._filtered = data

    def reset_filters(self):
        self._ensure_loaded()
        self._segment = None
        self._start = None
        self._end = None
        self._apply_filters()
        return self._filtered

    def filter_by_segment(self, segment):
        """Filter by segment type; empty string or 'all' clears the segment filter."""
        self._ensure_loaded()
        name = (segment or "").strip()
        if name.lower() in ("", "all", "none"):
            self._segment = None
        else:
            match = [s for s in SEGMENT_TYPES if s.lower() == name.lower()]
            if not match:
                raise ValueError(f"Unknown segment type '{name}'. Options: {', '.join(SEGMENT_TYPES)}")
            self._segment = match[0]
        self._apply_filters()
        return self._filtered

    def filter_by_date_range(self, start, end):
        """Filter by transaction date range (inclusive). None leaves a bound open."""
        self._ensure_loaded()
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        self._start = start_ts
        self._end = end_ts
        self._apply_filters()
        return self._filtered

    def get_filtered_data(self):
        self._ensure_loaded()
        return self._filtered.copy()

    def segment_statistics(self):
        """Store count proportion and transaction amount contribution proportion per segment."""
        self._ensure_loaded()
        data = self._processed
        columns = ["segment", "store_count_proportion", "amount_contribution_proportion"]
        if data.empty:
            return pd.DataFrame(columns=columns)

        grouped = data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        total_stores = data["store_id"].nunique()
        total_amount = data["amount"].sum()
        grouped["store_count_proportion"] = (
            grouped["store_count"] / total_stores if total_stores else 0.0
        )
        grouped["amount_contribution_proportion"] = (
            grouped["amount_total"] / total_amount if total_amount else 0.0
        )
        grouped["store_count_proportion"] = grouped["store_count_proportion"].round(4)
        grouped["amount_contribution_proportion"] = grouped["amount_contribution_proportion"].round(4)
        grouped = grouped.sort_values("store_count", ascending=False, kind="mergesort")
        return grouped[columns].reset_index(drop=True)

    def format_table(self, df=None):
        """Render a DataFrame as a text table; the Data Detail Link column is last."""
        if df is None:
            self._ensure_loaded()
            df = self._filtered
        if df is None or df.empty:
            return "No records match the current filters."

        raw_cols = [c for c, _ in DISPLAY_SPEC]
        view = df[raw_cols].copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = view["monetary"].astype(float).round(2)
        view = view.rename(columns=dict(DISPLAY_SPEC))
        return view.to_string(index=False)

    def show(self):
        self._ensure_loaded()
        filters = []
        if self._segment:
            filters.append(f"segment={self._segment}")
        if self._start is not None:
            filters.append(f"start={self._start:%Y-%m-%d}")
        if self._end is not None:
            filters.append(f"end={self._end:%Y-%m-%d}")
        header = "Filters: " + (", ".join(filters) if filters else "none")
        print(header)
        print(self.format_table(self._filtered))
        print(f"Rows: {len(self._filtered)}")

    def show_segment_statistics(self):
        self._ensure_loaded()
        stats = self.segment_statistics()
        print(stats.to_string(index=False) if not stats.empty else "No segment statistics available.")

    def run_interactive(self):
        """Interactive query loop; the table is re-rendered after each filter change."""
        self._ensure_loaded()
        print("Interactive mode. Type 'help' for commands.")
        self.show()
        while True:
            try:
                line = input("store-ops> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            parts = line.strip().split()
            if not parts:
                continue
            cmd = parts[0].lower()
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    print(HELP_TEXT)
                elif cmd == "segment":
                    self.filter_by_segment(" ".join(parts[1:]))
                    self.show()
                elif cmd == "dates":
                    if len(parts) != 3:
                        raise ValueError("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    self.filter_by_date_range(parts[1], parts[2])
                    self.show()
                elif cmd == "reset":
                    self.reset_filters()
                    self.show()
                elif cmd == "show":
                    self.show()
                elif cmd == "segments":
                    self.show_segment_statistics()
                elif cmd == "segment-types":
                    print("\n".join(SEGMENT_TYPES))
                else:
                    print(f"Unknown command '{cmd}'. Type 'help' for commands.")
            except ValueError as exc:
                print(f"Error: {exc}")
