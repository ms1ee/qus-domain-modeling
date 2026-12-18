"""Command-line presentation and interactive filtering of processed results."""

import pandas as pd

try:
    from src.data_processor import DataProcessor
except ImportError:  # pragma: no cover - fallback when run from inside src/
    from data_processor import DataProcessor


DISPLAY_COLUMNS = [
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

HEADERS = {
    "biz_id": "Biz ID",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "avg_monthly_amount": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}


class DataDisplay:
    """Holds processed results and renders them as filterable tables."""

    def __init__(self):
        self._source = pd.DataFrame(columns=DISPLAY_COLUMNS)
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        """Load processed transactions and display them as a table."""
        if df is None or df.empty:
            self._source = pd.DataFrame(columns=DISPLAY_COLUMNS)
        else:
            rows = pd.DataFrame(
                {
                    "biz_id": df["biz_id"].astype(str),
                    "trans_date": pd.to_datetime(df["trans_date"]),
                    "store_id": df["store_id"].astype(str),
                    "brand_name": df["brand_name"].astype(str),
                    "org_path": df["org_path"].astype(str),
                    "private_domain_type": df["private_domain_type"].astype(str),
                    "segment": df["segment"].astype(str),
                    "avg_monthly_amount": pd.to_numeric(df["monetary"], errors="coerce"),
                    "value_tag": df["value_tag"].astype(str),
                    "detail_link": df["detail_link"].astype(str),
                },
                columns=DISPLAY_COLUMNS,
            )
            self._source = (
                rows.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
            )
        print(self._status_line())
        print(self.render_table())

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def filter_by_segment(self, segment):
        self._segment_filter = None if segment is None or str(segment).strip().lower() in ("", "all") else segment

    def filter_by_date_range(self, start_date=None, end_date=None):
        self._start_date = pd.Timestamp(start_date).normalize() if start_date is not None else None
        self._end_date = pd.Timestamp(end_date).normalize() if end_date is not None else None

    def reset_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def get_filtered_table(self):
        data = self._source
        if self._segment_filter is not None:
            data = data[data["segment"] == self._segment_filter]
        if self._start_date is not None or self._end_date is not None:
            day = data["trans_date"].dt.normalize()
            if self._start_date is not None:
                data = data[day >= self._start_date]
                day = data["trans_date"].dt.normalize()
            if self._end_date is not None:
                data = data[day <= self._end_date]
        return data.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def render_table(self, df=None):
        data = self.get_filtered_table() if df is None else df
        if data is None or data.empty:
            return "No records match the current filters."
        view = data[DISPLAY_COLUMNS].copy()
        view["trans_date"] = view["trans_date"].dt.strftime("%Y-%m-%d")
        view["avg_monthly_amount"] = view["avg_monthly_amount"].map(
            lambda v: "" if pd.isna(v) else f"{v:,.2f}"
        )
        view = view.rename(columns=HEADERS)
        return view.to_string(index=False, max_colwidth=None)

    def _status_line(self):
        seg = self._segment_filter or "All"
        start = self._start_date.strftime("%Y-%m-%d") if self._start_date is not None else "-"
        end = self._end_date.strftime("%Y-%m-%d") if self._end_date is not None else "-"
        count = len(self.get_filtered_table())
        return f"[Filters] segment={seg} | start={start} | end={end} | rows={count}"

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def _print_help(self):
        print("Commands:")
        print("  show                          Display the current filtered table")
        print("  segment <name>                Filter by RFM segment type (or 'segment all')")
        print("  dates <YYYY-MM-DD> <YYYY-MM-DD>  Filter by transaction date range (or 'dates clear')")
        print("  reset                         Clear all filters")
        print("  segments                      List available segment types")
        print("  help                          Show this help")
        print("  quit                          Exit")

    def _handle_segment(self, arg):
        name = arg.strip()
        if name.lower() in ("", "all", "clear"):
            self.filter_by_segment(None)
            return
        for segment in DataProcessor.SEGMENT_ORDER:
            if segment.lower() == name.lower():
                self.filter_by_segment(segment)
                return
        print(f"Unknown segment '{name}'. Available segments:")
        for segment in DataProcessor.SEGMENT_ORDER:
            print(f"  - {segment}")

    def _handle_dates(self, arg):
        parts = arg.split()
        if not parts or parts[0].lower() == "clear":
            self.filter_by_date_range(None, None)
            return
        if len(parts) != 2:
            print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
            return
        try:
            start = pd.to_datetime(parts[0], format="%Y-%m-%d")
            end = pd.to_datetime(parts[1], format="%Y-%m-%d")
        except (ValueError, TypeError):
            print("Dates must use the YYYY-MM-DD format.")
            return
        if start > end:
            print("Start date must not be later than end date.")
            return
        self.filter_by_date_range(start, end)

    def run_interactive(self):
        print("Store operations analytics - interactive query. Type 'help' for commands.")
        while True:
            try:
                line = input("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            command, _, arg = line.strip().partition(" ")
            command = command.lower()
            if command in ("quit", "exit", "q"):
                break
            if command == "help":
                self._print_help()
            elif command == "segments":
                for segment in DataProcessor.SEGMENT_ORDER:
                    print(f"  - {segment}")
                continue
            elif command == "segment":
                self._handle_segment(arg)
            elif command == "dates":
                self._handle_dates(arg)
            elif command == "reset":
                self.reset_filters()
            elif command in ("show", ""):
                pass
            else:
                print(f"Unknown command '{command}'. Type 'help' for commands.")
                continue
            print(self._status_line())
            print(self.render_table())
