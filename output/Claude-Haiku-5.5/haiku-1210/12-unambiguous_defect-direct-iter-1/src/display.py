"""Command-line display, drill-down links and interactive filtering."""

import pandas as pd

REQUIRED_COLUMNS = [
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
    "amount",
]

HELP_TEXT = (
    "Commands:\n"
    "  segment <name>            filter by RFM segment (e.g. High-Value Customer)\n"
    "  segment all               clear segment filter\n"
    "  dates <start> <end>       filter by transaction date range (YYYY-MM-DD)\n"
    "  dates all                 clear date filter\n"
    "  reset                     clear all filters\n"
    "  stats                     show segment store/amount proportions\n"
    "  show                      show the current table\n"
    "  help                      show this help\n"
    "  quit                      exit"
)


class DataDisplay:
    """Displays processed high-value store data as a table with filters."""

    def __init__(self):
        self._data = None
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError("processed data is missing columns: {}".format(missing))
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data.reset_index(drop=True)
        self.reset_filters()

    def _check_loaded(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded")

    def filter_by_segment(self, segment):
        """Set (or clear with None) the segment filter; returns filtered data."""
        self._segment = segment if segment else None
        return self.get_filtered_data()

    def filter_by_date_range(self, start, end):
        """Set the date range filter (inclusive); returns filtered data."""
        self._start = pd.to_datetime(start) if start else None
        self._end = pd.to_datetime(end) if end else None
        return self.get_filtered_data()

    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    def get_filtered_data(self):
        self._check_loaded()
        df = self._data
        if self._segment:
            df = df[df["segment"].astype(str).str.lower() == self._segment.lower()]
        if self._start is not None:
            df = df[df["trans_date"] >= self._start]
        if self._end is not None:
            df = df[df["trans_date"] < self._end + pd.Timedelta(days=1)]
        return df.reset_index(drop=True)

    def build_table(self, df=None):
        """Build the display table ordered by biz_id and trans_date."""
        if df is None:
            df = self.get_filtered_data()
        if df.empty:
            return pd.DataFrame(
                columns=[
                    "biz_id",
                    "trans_date",
                    "store_id",
                    "brand",
                    "org_path",
                    "private_domain_type",
                    "rfm_segment",
                    "avg_monthly_amount",
                    "value_tag",
                    "Data Detail Link",
                ]
            )
        table = df.sort_values(["biz_id", "trans_date"]).copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table[
            [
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
        ]
        table.columns = [
            "biz_id",
            "trans_date",
            "store_id",
            "brand",
            "org_path",
            "private_domain_type",
            "rfm_segment",
            "avg_monthly_amount",
            "value_tag",
            "Data Detail Link",
        ]
        return table.reset_index(drop=True)

    def format_table(self):
        df = self.get_filtered_data()
        filters = []
        if self._segment:
            filters.append("segment={}".format(self._segment))
        if self._start is not None or self._end is not None:
            start = self._start.strftime("%Y-%m-%d") if self._start is not None else "-"
            end = self._end.strftime("%Y-%m-%d") if self._end is not None else "-"
            filters.append("dates={}..{}".format(start, end))
        header = "Filters: " + (", ".join(filters) if filters else "none")
        header += " | rows: {}".format(len(df))
        if df.empty:
            return header + "\nNo records match the current filters."
        table = self.build_table(df)
        return header + "\n" + table.to_string(index=False)

    def segment_statistics(self):
        """Store count proportion and transaction amount contribution per segment."""
        self._check_loaded()
        df = self._data
        if df.empty:
            return pd.DataFrame(
                columns=["segment", "store_count", "store_share", "amount_total", "amount_share"]
            )
        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        stores = df.drop_duplicates("store_id")[["store_id", "segment"]]
        store_counts = stores.groupby("segment")["store_id"].nunique()
        amounts = df.groupby("segment")["amount"].sum()
        segments = sorted(set(store_counts.index) | set(amounts.index))
        rows = []
        for seg in segments:
            count = int(store_counts.get(seg, 0))
            amt = float(amounts.get(seg, 0.0))
            rows.append(
                {
                    "segment": seg,
                    "store_count": count,
                    "store_share": count / total_stores if total_stores else 0.0,
                    "amount_total": round(amt, 2),
                    "amount_share": amt / total_amount if total_amount else 0.0,
                }
            )
        result = pd.DataFrame(rows)
        result["store_share"] = result["store_share"].map(lambda v: "{:.2%}".format(v))
        result["amount_share"] = result["amount_share"].map(lambda v: "{:.2%}".format(v))
        return result

    def format_segment_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            return "No segment statistics available."
        return stats.to_string(index=False)

    def interactive_loop(self, input_func=input, output_func=print):
        """Interactive query loop; the table is re-rendered after each command."""
        self._check_loaded()
        output_func(HELP_TEXT)
        output_func(self.format_table())
        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            command = raw.strip()
            if not command:
                continue
            parts = command.split(maxsplit=1)
            name = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if name in ("quit", "exit", "q"):
                break
            elif name == "segment":
                if not arg:
                    output_func("Please provide a segment name.")
                elif arg.lower() in ("all", "none"):
                    self.filter_by_segment(None)
                else:
                    self.filter_by_segment(arg)
            elif name == "dates":
                pieces = arg.split()
                if not pieces:
                    output_func("Usage: dates <start> <end> | dates all")
                elif pieces[0].lower() == "all":
                    self._start = None
                    self._end = None
                elif len(pieces) != 2:
                    output_func("Usage: dates <start> <end> (YYYY-MM-DD)")
                else:
                    try:
                        self.filter_by_date_range(pieces[0], pieces[1])
                    except (ValueError, TypeError):
                        output_func("Invalid date format; use YYYY-MM-DD.")
            elif name == "reset":
                self.reset_filters()
            elif name == "stats":
                output_func(self.format_segment_statistics())
            elif name == "show":
                pass
            elif name == "help":
                output_func(HELP_TEXT)
            else:
                output_func("Unknown command. Type 'help' for the command list.")
            output_func(self.format_table())
