"""Command-line display and interactive query of processed store data."""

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

DISPLAY_RENAME = {
    "biz_id": "Biz ID",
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

SEGMENT_NAMES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General New Customer",
    "General Development Customer",
]

HELP_TEXT = """Commands:
  show                       Show the current (filtered) table
  segments                   Show segment statistics
  segment <name>             Filter by RFM segment, e.g. segment High-Value Customer
  dates <start> <end>        Filter by transaction date range (YYYY-MM-DD)
  link <row number>          Print the copyable data detail link of a row
  reset                      Clear all filters
  help                       Show this help
  quit                       Exit"""


class DataDisplay:
    """Displays processed data as a table and supports interactive filtering."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._view = pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    # ------------------------------------------------------------------
    # Loading and filtering
    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        data = df.copy() if df is not None else pd.DataFrame()
        if not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self._data = data
        self.clear_filters()

    def clear_filters(self):
        self._segment = None
        self._start = None
        self._end = None
        self._refresh()

    def filter_by_segment(self, segment):
        """Filter the table by RFM segment (case-insensitive).

        Passing None or an empty string removes the segment filter.
        Raises ValueError for unknown segment names.
        """
        if segment is None or str(segment).strip() == "":
            self._segment = None
        else:
            resolved = self._resolve_segment(str(segment))
            if resolved is None:
                raise ValueError(
                    f"Unknown segment '{segment}'. Valid segments: {', '.join(SEGMENT_NAMES)}"
                )
            self._segment = resolved
        self._refresh()
        return self.get_filtered_data()

    def filter_by_date_range(self, start=None, end=None):
        """Filter by transaction date range (inclusive). Accepts strings or None."""
        start_ts = self._parse_date(start)
        end_ts = self._parse_date(end)
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        self._start = start_ts
        self._end = end_ts
        self._refresh()
        return self.get_filtered_data()

    def get_filtered_data(self):
        """Return a copy of the currently filtered rows."""
        return self._view.copy()

    def _resolve_segment(self, text):
        target = text.strip().lower()
        for name in SEGMENT_NAMES:
            if name.lower() == target:
                return name
        return None

    @staticmethod
    def _parse_date(value):
        if value is None or str(value).strip() == "":
            return None
        try:
            return pd.to_datetime(str(value).strip(), format="%Y-%m-%d")
        except (ValueError, TypeError):
            raise ValueError(f"Invalid date '{value}'. Use YYYY-MM-DD.")

    def _refresh(self):
        view = self._data
        if view.empty:
            self._view = view.copy()
            return
        mask = pd.Series(True, index=view.index)
        if self._segment is not None:
            mask &= view["segment"] == self._segment
        if self._start is not None:
            mask &= view["trans_date"] >= self._start
        if self._end is not None:
            mask &= view["trans_date"] < self._end + pd.Timedelta(days=1)
        self._view = view.loc[mask].reset_index(drop=True)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def format_table(self, df=None):
        """Render rows as a text table."""
        data = self._view if df is None else df
        if data is None or data.empty:
            return "No records match the current filters."
        show = data[DISPLAY_COLUMNS].copy()
        show["trans_date"] = pd.to_datetime(show["trans_date"]).dt.strftime("%Y-%m-%d")
        show["monetary"] = show["monetary"].map(lambda v: f"{float(v):,.2f}")
        show = show.rename(columns=DISPLAY_RENAME)
        show.index = range(1, len(show) + 1)
        show.index.name = "No."
        return show.to_string()

    def format_segment_summary(self):
        """Render segment store-count and amount-contribution proportions."""
        if self._data.empty:
            return "No data loaded."
        stats = self._segment_statistics(self._data)
        show = stats.copy()
        show["store_ratio"] = show["store_ratio"].map(lambda v: f"{v:.2%}")
        show["amount_ratio"] = show["amount_ratio"].map(lambda v: f"{v:.2%}")
        show["amount_total"] = show["amount_total"].map(lambda v: f"{float(v):,.2f}")
        show = show.rename(columns={
            "segment": "RFM Segment",
            "store_count": "Stores",
            "store_ratio": "Store Share",
            "amount_total": "Total Amount",
            "amount_ratio": "Amount Share",
        })
        return show.to_string(index=False)

    @staticmethod
    def _segment_statistics(data):
        grouped = data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        )
        grouped = grouped.reindex(SEGMENT_NAMES, fill_value=0)
        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = grouped["amount_total"] / total_amount if total_amount else 0.0
        grouped.index.name = "segment"
        return grouped.reset_index()

    def _status_line(self):
        start = self._start.strftime("%Y-%m-%d") if self._start is not None else "-"
        end = self._end.strftime("%Y-%m-%d") if self._end is not None else "-"
        segment = self._segment if self._segment is not None else "All"
        return (f"Records: {len(self._view)} | Segment: {segment} | "
                f"Dates: {start} to {end}")

    def show(self, output_func=print):
        """Print the status line and the current table."""
        output_func(self._status_line())
        output_func(self.format_table())

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def run_interactive(self, input_func=input, output_func=print):
        """Run the interactive query loop."""
        output_func(HELP_TEXT)
        self.show(output_func)
        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            cmd = raw.strip()
            if not cmd:
                continue
            lower = cmd.lower()

            if lower in ("quit", "exit", "q"):
                break
            elif lower in ("help", "?"):
                output_func(HELP_TEXT)
            elif lower in ("show", "list"):
                self.show(output_func)
            elif lower == "segments":
                output_func(self.format_segment_summary())
            elif lower == "reset":
                self.clear_filters()
                self.show(output_func)
            elif lower == "segment" or lower.startswith("segment "):
                arg = cmd[len("segment"):].strip()
                if not arg:
                    output_func("Usage: segment <name>")
                    continue
                try:
                    self.filter_by_segment(arg)
                    self.show(output_func)
                except ValueError as exc:
                    output_func(str(exc))
            elif lower == "dates" or lower.startswith("dates "):
                parts = cmd.split()
                if len(parts) != 3:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    self.filter_by_date_range(parts[1], parts[2])
                    self.show(output_func)
                except ValueError as exc:
                    output_func(str(exc))
            elif lower == "link" or lower.startswith("link "):
                parts = cmd.split()
                if len(parts) != 2 or not parts[1].isdigit():
                    output_func("Usage: link <row number>")
                    continue
                row = int(parts[1])
                if self._view.empty or row < 1 or row > len(self._view):
                    output_func("Row number out of range.")
                    continue
                output_func(str(self._view.loc[row - 1, "detail_link"]))
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for the command list.")
