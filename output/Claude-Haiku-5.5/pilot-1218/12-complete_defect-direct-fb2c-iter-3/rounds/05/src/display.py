"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd


class DataDisplay:
    """Presents processed high-value store data as tables and supports interactive filtering."""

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
    HEADERS = {
        "biz_id": "Business Group",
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
    HELP_TEXT = (
        "Commands:\n"
        "  segment <name>          filter by RFM segment type (use 'segment all' to clear)\n"
        "  dates <start> <end>     filter by trans_date range, YYYY-MM-DD (use 'dates all' to clear)\n"
        "  segments                list segment types with record counts\n"
        "  show                    show the current filtered table\n"
        "  reset                   clear all filters\n"
        "  help                    show this help\n"
        "  quit                    exit"
    )

    def __init__(self):
        self.data = pd.DataFrame()
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("Processed data must not be None")
        self.data = df.copy()
        if "trans_date" in self.data.columns:
            self.data["trans_date"] = pd.to_datetime(self.data["trans_date"])
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def get_filtered_data(self):
        df = self.data
        if df is None or df.empty:
            return pd.DataFrame(columns=self.DISPLAY_COLUMNS)
        if self.segment_filter is not None:
            df = df[df["segment"] == self.segment_filter]
        if self.start_date is not None:
            df = df[df["trans_date"] >= self.start_date]
        if self.end_date is not None:
            df = df[df["trans_date"] < self.end_date + pd.Timedelta(days=1)]
        return df.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

    def set_segment_filter(self, segment):
        if segment is None or str(segment).strip().lower() in ("", "all"):
            self.segment_filter = None
        else:
            self.segment_filter = str(segment).strip()

    def set_date_range(self, start, end):
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        self.start_date = start_ts
        self.end_date = end_ts

    def clear_date_range(self):
        self.start_date = None
        self.end_date = None

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def format_table(self, df=None):
        if df is None:
            df = self.get_filtered_data()
        if df.empty:
            return "No matching records."
        columns = [c for c in self.DISPLAY_COLUMNS if c in df.columns]
        view = df[columns].copy()
        if "trans_date" in view.columns:
            view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in view.columns:
            view["monetary"] = view["monetary"].astype(float).round(2)
        view = view.rename(columns=self.HEADERS)
        return view.to_string(index=False)

    def print_table(self, output_func=print):
        df = self.get_filtered_data()
        output_func(self.format_table(df))
        output_func(f"Records: {len(df)}")

    def list_segments(self):
        if self.data is None or self.data.empty or "segment" not in self.data.columns:
            return "No segment data."
        counts = self.data.groupby("segment")["store_id"].nunique()
        lines = [f"  {name}: {count} store(s)" for name, count in counts.items()]
        return "Segments:\n" + "\n".join(lines)

    def run_interactive(self, input_func=input, output_func=print):
        output_func(self.HELP_TEXT)
        self.print_table(output_func)
        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            command = (raw or "").strip()
            if not command:
                continue
            parts = command.split()
            keyword = parts[0].lower()
            args = command[len(parts[0]):].strip()

            try:
                if keyword in ("quit", "exit", "q"):
                    break
                elif keyword == "help":
                    output_func(self.HELP_TEXT)
                elif keyword == "segment":
                    if not args:
                        output_func("Usage: segment <name>")
                        continue
                    self.set_segment_filter(args)
                    self.print_table(output_func)
                elif keyword == "dates":
                    tokens = args.split()
                    if len(tokens) == 1 and tokens[0].lower() == "all":
                        self.clear_date_range()
                    elif len(tokens) == 2:
                        self.set_date_range(tokens[0], tokens[1])
                    else:
                        output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD> | dates all")
                        continue
                    self.print_table(output_func)
                elif keyword == "segments":
                    output_func(self.list_segments())
                elif keyword == "show":
                    self.print_table(output_func)
                elif keyword == "reset":
                    self.reset_filters()
                    self.print_table(output_func)
                else:
                    output_func(f"Unknown command: {keyword}. Type 'help' for commands.")
            except ValueError as exc:
                output_func(f"Invalid input: {exc}")
