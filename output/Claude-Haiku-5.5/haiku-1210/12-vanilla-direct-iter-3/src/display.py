"""Command-line display, filtering, statistics and interactive query."""

import pandas as pd

TABLE_HEADERS = {
    "biz_id": "Biz ID",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

HELP_TEXT = """Commands:
  segments                     list available RFM segment types
  segment <name>               filter by segment type (no name clears it)
  date <YYYY-MM-DD> [end]      filter by date range (single date or start end)
  date clear                   clear the date filter
  stats                        show segment store-count and amount proportions
  all | reset                  clear all filters
  help                         show this help
  quit | exit                  leave interactive mode"""


class DataDisplay:
    """Presents processed analytics data as a table and supports filtering."""

    def __init__(self):
        self.processed_df = None
        self.segment_filter = None
        self.date_start = None
        self.date_end = None

    # ------------------------------------------------------------------ #
    # Loading and basic access
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self.processed_df = data.reset_index(drop=True)

    def _base(self, df=None):
        if df is not None:
            return df
        if self.processed_df is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")
        return self.processed_df

    def list_segments(self):
        if self.processed_df is None or self.processed_df.empty:
            return []
        return sorted(self.processed_df["segment"].dropna().unique().tolist())

    # ------------------------------------------------------------------ #
    # Filtering
    # ------------------------------------------------------------------ #
    def filter_by_segment(self, segment, df=None):
        data = self._base(df)
        if segment is None or str(segment).strip() == "":
            return data
        target = str(segment).strip().lower()
        return data[data["segment"].astype(str).str.lower() == target]

    def filter_by_date_range(self, start=None, end=None, df=None):
        data = self._base(df)
        if start is not None and str(start).strip() != "":
            data = data[data["trans_date"] >= self._to_timestamp(start)]
        if end is not None and str(end).strip() != "":
            end_ts = self._to_timestamp(end) + pd.Timedelta(days=1)
            data = data[data["trans_date"] < end_ts]
        return data

    def set_filters(self, segment=None, start=None, end=None):
        """Set active filters. Raises ValueError for invalid dates."""
        self.segment_filter = self._canonical_segment(segment) if segment else None
        self.date_start = self._to_timestamp(start) if start else None
        self.date_end = self._to_timestamp(end) if end else None
        if self.date_start is not None and self.date_end is not None:
            if self.date_start > self.date_end:
                raise ValueError("start date is later than end date")

    def current_view(self):
        data = self.filter_by_segment(self.segment_filter)
        data = self.filter_by_date_range(
            self.date_start, self.date_end, df=data
        ) if (self.date_start is not None or self.date_end is not None) else data
        return data

    def _canonical_segment(self, name):
        target = str(name).strip().lower()
        for seg in self.list_segments():
            if seg.lower() == target:
                return seg
        return str(name).strip()

    @staticmethod
    def _to_timestamp(value):
        try:
            return pd.Timestamp(value).normalize()
        except (ValueError, TypeError):
            raise ValueError(f"Invalid date: {value}")

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def segment_statistics(self, df=None):
        data = self._base(df)
        columns = [
            "segment",
            "store_count",
            "store_ratio",
            "amount_total",
            "amount_ratio",
        ]
        if data.empty:
            return pd.DataFrame(columns=columns)

        store_counts = data.groupby("segment")["store_id"].nunique()
        amount_totals = data.groupby("segment")["amount"].sum()
        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())

        stats = pd.DataFrame(
            {"store_count": store_counts, "amount_total": amount_totals}
        )
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = (
            stats["amount_total"] / total_amount if total_amount else 0.0
        )
        stats = stats.reset_index()
        stats["store_ratio"] = stats["store_ratio"].round(4)
        stats["amount_ratio"] = stats["amount_ratio"].round(4)
        stats["amount_total"] = stats["amount_total"].round(2)
        return stats[columns]

    def render_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No segment statistics available."
        return "Segment statistics:\n" + stats.to_string(index=False)

    # ------------------------------------------------------------------ #
    # Table rendering
    # ------------------------------------------------------------------ #
    def build_table(self, df):
        headers = list(TABLE_HEADERS.values())
        if df is None or df.empty:
            return pd.DataFrame(columns=headers)

        data = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        table = pd.DataFrame(
            {
                "Biz ID": data["biz_id"].values,
                "Trans Date": pd.to_datetime(data["trans_date"]).dt.strftime("%Y-%m-%d").values,
                "Store ID": data["store_id"].values,
                "Brand": data["brand_name"].values,
                "Org Path": data["org_path"].values,
                "Private Domain Type": data["private_domain_type"].values,
                "RFM Segment": data["segment"].values,
                "Avg Monthly Amount": data["monetary"].round(2).values,
                "Value Tag": data["value_tag"].values,
                "Data Detail Link": data["detail_link"].values,
            }
        )
        return table.reset_index(drop=True)

    def _filter_summary(self, row_count):
        seg = self.segment_filter or "All"
        start = self.date_start.strftime("%Y-%m-%d") if self.date_start is not None else "any"
        end = self.date_end.strftime("%Y-%m-%d") if self.date_end is not None else "any"
        return (
            f"Filters -> segment: {seg} | dates: {start} to {end} | rows: {row_count}"
        )

    def render(self, df=None):
        view = self.current_view() if df is None else df
        table = self.build_table(view)
        summary = self._filter_summary(len(view))
        if table.empty:
            return f"{summary}\nNo records match the current filters."
        return f"{summary}\n{table.to_string(index=False)}"

    def show(self, df=None):
        print(self.render(df))

    # ------------------------------------------------------------------ #
    # Interactive query
    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        output_func("Interactive query mode. Type 'help' for commands.")
        self.show()
        while True:
            try:
                line = input_func("filter> ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if not line:
                continue

            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
                continue
            elif cmd == "segments":
                segments = self.list_segments()
                output_func("Segments:\n  " + "\n  ".join(segments) if segments else "No segments.")
                continue
            elif cmd == "stats":
                output_func(self.render_statistics(self.current_view()))
                continue
            elif cmd == "segment":
                if arg:
                    self.segment_filter = self._canonical_segment(arg)
                    if self.segment_filter not in self.list_segments():
                        output_func(f"Warning: '{arg}' is not a known segment type.")
                else:
                    self.segment_filter = None
            elif cmd == "date":
                parts = arg.split()
                try:
                    if not parts or parts[0].lower() == "clear":
                        self.date_start = None
                        self.date_end = None
                    elif len(parts) == 1:
                        self.date_start = self._to_timestamp(parts[0])
                        self.date_end = self.date_start
                    elif len(parts) == 2:
                        start = self._to_timestamp(parts[0])
                        end = self._to_timestamp(parts[1])
                        if start > end:
                            raise ValueError("start date is later than end date")
                        self.date_start, self.date_end = start, end
                    else:
                        output_func("Usage: date <YYYY-MM-DD> [end] | date clear")
                        continue
                except ValueError as exc:
                    output_func(f"Error: {exc}")
                    continue
            elif cmd in ("all", "reset"):
                self.segment_filter = None
                self.date_start = None
                self.date_end = None
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
                continue

            self.show()
        output_func("Exiting interactive mode.")
