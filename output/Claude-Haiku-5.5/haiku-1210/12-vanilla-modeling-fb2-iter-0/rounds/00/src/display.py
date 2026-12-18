"""Command-line tabular display and interactive filtering of processed store analytics."""

import pandas as pd

from data_processor import SEGMENT_NAMES, compute_segment_statistics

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

TABLE_HEADERS = {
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

HELP_TEXT = """Commands:
  show                          Show the table with the current filters
  segment <name|all>            Filter by RFM segment type (e.g. High-Value Customer)
  dates <start> <end>           Filter by transaction date range, format YYYY-MM-DD
  dates all                     Clear the date filter
  reset                         Clear all filters
  stats                         Segment store-count and amount-contribution proportions
  segments                      List available segment types
  help                          Show this help
  quit                          Exit"""


class DataDisplay:
    """Holds processed data, applies filters and renders tables."""

    def __init__(self):
        self._data = pd.DataFrame(columns=DISPLAY_COLUMNS)
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in DISPLAY_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort").reset_index(drop=True)
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ------------------------------------------------------------------ #
    @staticmethod
    def _resolve_segment(name):
        if name is None:
            return None
        cleaned = str(name).strip()
        if cleaned == "" or cleaned.lower() in ("all", "none"):
            return None
        for seg in SEGMENT_NAMES:
            if seg.lower() == cleaned.lower():
                return seg
        raise ValueError(f"unknown segment '{cleaned}'. Available: {', '.join(SEGMENT_NAMES)}")

    @staticmethod
    def _parse_date(value):
        try:
            return pd.Timestamp(pd.to_datetime(str(value).strip(), format="%Y-%m-%d"))
        except (ValueError, TypeError) as exc:
            raise ValueError(f"invalid date '{value}', expected YYYY-MM-DD") from exc

    def filter_by_segment(self, segment):
        """Set (or clear with None/'all') the segment filter and return the filtered data."""
        self._segment_filter = self._resolve_segment(segment)
        return self.get_filtered_data()

    def filter_by_date_range(self, start, end):
        """Set (or clear with None) the inclusive date range and return the filtered data."""
        if start is None and end is None:
            self._start_date = None
            self._end_date = None
            return self.get_filtered_data()
        if start is None or end is None:
            raise ValueError("both start and end dates are required")
        start_ts = self._parse_date(start)
        end_ts = self._parse_date(end)
        if start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self._start_date = start_ts
        self._end_date = end_ts
        return self.get_filtered_data()

    def clear_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None
        return self.get_filtered_data()

    def get_filtered_data(self):
        data = self._data
        mask = pd.Series(True, index=data.index)
        if self._segment_filter is not None:
            mask &= data["segment"] == self._segment_filter
        if self._start_date is not None and self._end_date is not None:
            mask &= (data["trans_date"] >= self._start_date) & (
                data["trans_date"] < self._end_date + pd.Timedelta(days=1)
            )
        return data[mask].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    def render_table(self, df=None):
        """Return the table as a formatted string."""
        if df is None:
            df = self.get_filtered_data()
        if df.empty:
            return "No records match the current filters."
        view = df[DISPLAY_COLUMNS].copy()
        view["trans_date"] = view["trans_date"].dt.strftime("%Y-%m-%d")
        view["monetary"] = view["monetary"].astype(float).round(2)
        view = view.rename(columns=TABLE_HEADERS)
        return view.to_string(index=False) + f"\n\nRows: {len(view)}"

    def render_stats(self):
        stats = compute_segment_statistics(self._data)
        if stats.empty:
            return "No segment statistics available."
        return stats.to_string(index=False)

    def _status(self):
        seg = self._segment_filter if self._segment_filter else "all"
        if self._start_date is not None and self._end_date is not None:
            dates = f"{self._start_date:%Y-%m-%d} to {self._end_date:%Y-%m-%d}"
        else:
            dates = "all"
        return f"Filters -> segment: {seg} | dates: {dates}"

    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop; the table is refreshed after every command."""
        out = output_func
        out(HELP_TEXT)
        out(self._status())
        out(self.render_table())

        while True:
            try:
                raw = input_func("analytics> ")
            except (EOFError, KeyboardInterrupt):
                out("")
                break
            parts = raw.strip().split()
            if not parts:
                continue
            cmd = parts[0].lower()
            args = parts[1:]
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    out(HELP_TEXT)
                elif cmd == "segments":
                    out("\n".join(SEGMENT_NAMES))
                elif cmd == "segment":
                    self.filter_by_segment(" ".join(args) if args else None)
                    out(self._status())
                    out(self.render_table())
                elif cmd == "dates":
                    if len(args) == 1 and args[0].lower() == "all":
                        self.filter_by_date_range(None, None)
                    elif len(args) == 2:
                        self.filter_by_date_range(args[0], args[1])
                    else:
                        raise ValueError("usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates all")
                    out(self._status())
                    out(self.render_table())
                elif cmd == "reset":
                    self.clear_filters()
                    out(self._status())
                    out(self.render_table())
                elif cmd == "show":
                    out(self._status())
                    out(self.render_table())
                elif cmd == "stats":
                    out(self.render_stats())
                else:
                    out(f"Unknown command '{cmd}'. Type 'help' for the command list.")
            except ValueError as exc:
                out(f"Error: {exc}")
