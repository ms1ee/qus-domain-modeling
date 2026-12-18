"""Command-line tabular display and interactive query of processed store data."""
import pandas as pd


class DataDisplay:
    """Holds processed transaction data and renders filtered tables."""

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

    HEADER_MAP = {
        "biz_id": "biz_id",
        "trans_date": "trans_date",
        "store_id": "store_id",
        "brand_name": "brand",
        "org_path": "org_path",
        "private_domain_type": "private_domain_type",
        "segment": "rfm_segment",
        "monetary": "avg_monthly_amount",
        "value_tag": "value_tag",
        "detail_link": "data_detail_link",
    }

    HELP_TEXT = (
        "Commands:\n"
        "  segments                      list segment types\n"
        "  segment <name>                filter by segment type (e.g. High-Value Customer)\n"
        "  segment all                   clear segment filter\n"
        "  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range\n"
        "  dates all                     clear date filter\n"
        "  reset                         clear all filters\n"
        "  show                          show the current table\n"
        "  help                          show this help\n"
        "  quit                          exit"
    )

    def __init__(self):
        self.processed_df = pd.DataFrame(columns=self.DISPLAY_COLUMNS)
        self.segment_filter = None
        self.date_range = None

    def load_processed_data(self, df):
        data = df.copy()
        for col in self.DISPLAY_COLUMNS:
            if col not in data.columns:
                data[col] = None
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self.processed_df = data.sort_values(
            ["biz_id", "trans_date"], kind="mergesort"
        ).reset_index(drop=True)
        self.segment_filter = None
        self.date_range = None

    def list_segments(self):
        if self.processed_df.empty:
            return "No data loaded."
        counts = (
            self.processed_df.groupby("segment")["store_id"]
            .nunique()
            .sort_values(ascending=False)
        )
        return "\n".join(f"  {seg}: {cnt} store(s)" for seg, cnt in counts.items())

    def set_segment_filter(self, name):
        """Set segment filter (case-insensitive). Returns False if unknown."""
        for seg in self.processed_df["segment"].dropna().unique():
            if str(seg).lower() == name.strip().lower():
                self.segment_filter = seg
                return True
        return False

    def clear_segment_filter(self):
        self.segment_filter = None

    def set_date_range(self, start_str, end_str):
        """Set inclusive date range. Returns False if dates are invalid."""
        try:
            start = pd.Timestamp(start_str).normalize()
            end = pd.Timestamp(end_str).normalize()
        except (ValueError, TypeError):
            return False
        if end < start:
            return False
        self.date_range = (start, end)
        return True

    def clear_date_range(self):
        self.date_range = None

    def reset_filters(self):
        self.segment_filter = None
        self.date_range = None

    def get_filtered_data(self):
        view = self.processed_df
        if self.segment_filter is not None:
            view = view[view["segment"] == self.segment_filter]
        if self.date_range is not None:
            start, end = self.date_range
            view = view[
                (view["trans_date"] >= start)
                & (view["trans_date"] < end + pd.Timedelta(days=1))
            ]
        return view

    def render_table(self, df=None):
        view = self.get_filtered_data() if df is None else df
        if view.empty:
            return "No records match the current filter."
        out = view[self.DISPLAY_COLUMNS].copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"]).dt.strftime("%Y-%m-%d")
        out["monetary"] = pd.to_numeric(out["monetary"], errors="coerce").round(2)
        out = out.rename(columns=self.HEADER_MAP)
        return out.to_string(index=False)

    def _status_line(self):
        view = self.get_filtered_data()
        seg = self.segment_filter if self.segment_filter is not None else "all"
        if self.date_range is not None:
            dates = f"{self.date_range[0]:%Y-%m-%d} to {self.date_range[1]:%Y-%m-%d}"
        else:
            dates = "all"
        return (
            f"[segment: {seg} | dates: {dates} | rows: {len(view)}]"
        )

    def _show(self, output_func):
        output_func(self._status_line())
        output_func(self.render_table())

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop; the table refreshes after every command."""
        output_func(self.HELP_TEXT)
        self._show(output_func)
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            cmd, _, arg = line.strip().partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(self.HELP_TEXT)
            elif cmd == "segments":
                output_func(self.list_segments())
                continue
            elif cmd == "segment":
                if not arg or arg.lower() == "all":
                    self.clear_segment_filter()
                elif not self.set_segment_filter(arg):
                    output_func(f"Unknown segment: {arg}")
                    output_func(self.list_segments())
                    continue
            elif cmd == "dates":
                parts = arg.split()
                if not parts or (len(parts) == 1 and parts[0].lower() == "all"):
                    self.clear_date_range()
                elif len(parts) == 2 and self.set_date_range(parts[0], parts[1]):
                    pass
                else:
                    output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD> (start <= end)")
                    continue
            elif cmd == "reset":
                self.reset_filters()
            elif cmd == "show" or cmd == "":
                pass
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for options.")
                continue
            self._show(output_func)
        return None
