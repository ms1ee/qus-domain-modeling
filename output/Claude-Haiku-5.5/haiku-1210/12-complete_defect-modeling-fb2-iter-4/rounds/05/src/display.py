"""Command-line tabular display and interactive query for processed store data."""

from urllib.parse import urlencode

import pandas as pd

from data_processor import DataProcessor

DETAIL_BASE_URL = "https://retail-analytics.example.com/simulated/detail"

REPORT_SOURCE_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "monetary",
    "value_tag",
]

REPORT_HEADERS = {
    "biz_id": "Biz ID",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "data_detail_link": "Data Detail Link",
}

HELP_TEXT = (
    "Commands:\n"
    "  segments                      list available RFM segment types\n"
    "  segment <name>                filter by segment type (e.g. segment High-Value Customer)\n"
    "  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range (inclusive)\n"
    "  clear                         remove all filters\n"
    "  show                          show the current filtered table\n"
    "  stats                         show segment statistics\n"
    "  help                          show this help\n"
    "  quit                          exit"
)


def build_detail_link(store_id, biz_id, trans_date):
    """Copyable data detail link with store ID, business group and date (YYYY-MM-DD) filled in."""
    date_str = pd.to_datetime(trans_date).strftime("%Y-%m-%d")
    query = urlencode({"store_id": store_id, "biz_id": biz_id, "trans_date": date_str})
    return f"{DETAIL_BASE_URL}?{query}"


class DataDisplay:
    """Holds processed data, applies filters and renders the report table."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._filtered = pd.DataFrame()
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    # ------------------------------------------------------------ loading
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in REPORT_SOURCE_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self._data = data
        self.clear_filters()

    # ------------------------------------------------------------ filters
    def filter_by_segment(self, segment_type):
        if segment_type is None or str(segment_type).strip() == "":
            self._segment_filter = None
        else:
            name = str(segment_type).strip()
            canonical = self._match_segment(name)
            self._segment_filter = canonical if canonical is not None else name
        self._apply_filters()
        return self._filtered

    def filter_by_date_range(self, start_date=None, end_date=None):
        start = pd.to_datetime(start_date) if start_date not in (None, "") else None
        end = pd.to_datetime(end_date) if end_date not in (None, "") else None
        if start is not None and end is not None and start > end:
            raise ValueError("start date must not be later than end date")
        self._start_date = start
        self._end_date = end
        self._apply_filters()
        return self._filtered

    def clear_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None
        self._apply_filters()

    def get_segments(self):
        if self._data.empty:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def get_filtered_data(self):
        return self._filtered.copy()

    def _match_segment(self, name):
        for seg in self.get_segments():
            if seg.lower() == name.lower():
                return seg
        return None

    def _apply_filters(self):
        df = self._data
        if df.empty:
            self._filtered = df.copy()
            return
        if self._segment_filter is not None:
            df = df[df["segment"].str.lower() == self._segment_filter.lower()]
        if self._start_date is not None:
            df = df[df["trans_date"] >= self._start_date]
        if self._end_date is not None:
            df = df[df["trans_date"] < self._end_date + pd.Timedelta(days=1)]
        self._filtered = df.copy()

    # ------------------------------------------------------------ rendering
    def build_report_table(self, df=None):
        src = self._filtered if df is None else df
        if src is None or src.empty:
            return pd.DataFrame(columns=list(REPORT_HEADERS.values()))
        table = src[REPORT_SOURCE_COLUMNS].copy()
        table = table.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        table["data_detail_link"] = [
            build_detail_link(sid, bid, td)
            for sid, bid, td in zip(table["store_id"], table["biz_id"], table["trans_date"])
        ]
        table = table.rename(columns=REPORT_HEADERS).reset_index(drop=True)
        return table

    def render_table(self, df=None):
        table = self.build_report_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def render_segment_statistics(self):
        if self._data.empty:
            return "No data loaded."
        stats = DataProcessor().segment_statistics(self._data)
        display = stats.copy()
        display["store_count_proportion"] = (display["store_count_proportion"] * 100).round(2).astype(str) + "%"
        display["amount_contribution_proportion"] = (
            display["amount_contribution_proportion"] * 100
        ).round(2).astype(str) + "%"
        display["total_amount"] = display["total_amount"].round(2)
        return display.to_string(index=False)

    # ------------------------------------------------------------ interaction
    def interactive_session(self, input_func=input, output_func=print):
        output_func(HELP_TEXT)
        output_func(self.render_table())
        while True:
            try:
                line = input_func("query> ")
            except EOFError:
                break
            parts = line.strip().split()
            if not parts:
                continue
            cmd = parts[0].lower()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
                continue
            elif cmd == "segments":
                segs = self.get_segments()
                output_func("\n".join(segs) if segs else "No segments available.")
                continue
            elif cmd == "segment":
                if len(parts) < 2:
                    output_func("Usage: segment <segment type>")
                    continue
                name = " ".join(parts[1:])
                if self._match_segment(name) is None:
                    output_func(f"Warning: '{name}' is not a known segment; no records will match.")
                self.filter_by_segment(name)
            elif cmd == "dates":
                if len(parts) != 3:
                    output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    self.filter_by_date_range(parts[1], parts[2])
                except (ValueError, TypeError) as exc:
                    output_func(f"Invalid date range: {exc}")
                    continue
            elif cmd == "clear":
                self.clear_filters()
            elif cmd == "stats":
                output_func(self.render_segment_statistics())
                continue
            elif cmd == "show":
                pass
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
                continue
            output_func(self.render_table())
