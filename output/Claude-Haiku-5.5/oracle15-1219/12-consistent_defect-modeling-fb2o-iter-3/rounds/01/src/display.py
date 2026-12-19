"""Command-line tabular display and interactive query for processed store data."""

import pandas as pd


class DataDisplay:
    """Presents processed analytics data as tables and supports interactive filtering."""

    COLUMN_LABELS = {
        "biz_id": "Business Group",
        "trans_date": "Trans Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Path",
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "avg_monthly_amount": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "store_link": "Store Link",
        "detail_link": "Data Detail Link",
    }

    def __init__(self):
        self._data = None
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def load_processed_data(self, df):
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data["avg_monthly_amount"] = data["monetary"]
        data["store_link"] = [
            f"repo://{repo}/{sid}?date={d:%Y-%m-%d}"
            for repo, sid, d in zip(data["git_repo"], data["store_id"], data["trans_date"])
        ]
        self._data = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def _check_loaded(self):
        if self._data is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def filter_by_segment(self, segment, df=None):
        self._check_loaded()
        source = self._data if df is None else df
        if not segment:
            return source.copy()
        return source[source["segment"] == segment].copy()

    def filter_by_date_range(self, start=None, end=None, df=None):
        self._check_loaded()
        source = self._data if df is None else df
        result = source
        if start is not None:
            result = result[result["trans_date"] >= pd.to_datetime(start)]
        if end is not None:
            result = result[result["trans_date"] <= pd.to_datetime(end)]
        return result.copy()

    def _current_view(self):
        view = self._data
        if self._segment_filter:
            view = self.filter_by_segment(self._segment_filter, df=view)
        if self._start_date is not None or self._end_date is not None:
            view = self.filter_by_date_range(self._start_date, self._end_date, df=view)
        return view

    # ------------------------------------------------------------------
    # Tables and statistics
    # ------------------------------------------------------------------
    def get_table(self, df=None):
        self._check_loaded()
        source = self._data if df is None else df
        columns = list(self.COLUMN_LABELS.keys())
        table = source[columns].copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["avg_monthly_amount"] = table["avg_monthly_amount"].astype(float).round(2)
        table = table.rename(columns=self.COLUMN_LABELS)
        return table.reset_index(drop=True)

    def render(self, df=None):
        table = self.get_table(df)
        if table.empty:
            return "No records match the current filter."
        return table.to_string(index=False)

    def show(self, df=None):
        print(self.render(df))

    def segment_statistics(self, df=None):
        """Store count proportion and transaction amount contribution per segment."""
        self._check_loaded()
        source = self._data if df is None else df
        columns = ["segment", "store_count", "store_count_proportion", "amount", "amount_contribution_proportion"]
        if source.empty:
            return pd.DataFrame(columns=columns)

        total_stores = source["store_id"].nunique()
        total_amount = float(source["amount"].sum())
        rows = []
        for segment, group in source.groupby("segment"):
            store_count = group["store_id"].nunique()
            amount = float(group["amount"].sum())
            rows.append(
                {
                    "segment": segment,
                    "store_count": int(store_count),
                    "store_count_proportion": store_count / total_stores if total_stores else 0.0,
                    "amount": amount,
                    "amount_contribution_proportion": amount / total_amount if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns).sort_values(
            "store_count", ascending=False
        ).reset_index(drop=True)

    def list_segments(self):
        self._check_loaded()
        return sorted(self._data["segment"].dropna().unique().tolist())

    # ------------------------------------------------------------------
    # Interactive query
    # ------------------------------------------------------------------
    HELP_TEXT = (
        "Commands:\n"
        "  segments                     list available segment types\n"
        "  segment <name>               filter by segment type (e.g. High-Value Customer)\n"
        "  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range\n"
        "  stats                        show segment statistics\n"
        "  clear                        remove all filters\n"
        "  show                         show the current filtered table\n"
        "  help                         show this help\n"
        "  quit                         exit"
    )

    def run_interactive(self, input_func=input):
        self._check_loaded()
        print(self.HELP_TEXT)
        self._print_current()
        while True:
            try:
                line = input_func("query> ")
            except EOFError:
                print()
                break
            if line is None:
                break
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            command = parts[0].lower()
            args = line[len(parts[0]):].strip()

            if command in ("quit", "exit", "q"):
                break
            elif command == "help":
                print(self.HELP_TEXT)
            elif command == "segments":
                for name in self.list_segments():
                    print(f"  - {name}")
            elif command == "segment":
                if not args:
                    print("Usage: segment <name>")
                elif args.lower() == "all":
                    self._segment_filter = None
                    self._print_current()
                else:
                    known = {s.lower(): s for s in self.list_segments()}
                    if args.lower() not in known:
                        print(f"Unknown segment '{args}'. Use 'segments' to list options.")
                    else:
                        self._segment_filter = known[args.lower()]
                        self._print_current()
            elif command == "dates":
                if len(parts) != 3:
                    print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                else:
                    try:
                        self._start_date = pd.to_datetime(parts[1])
                        self._end_date = pd.to_datetime(parts[2])
                        self._print_current()
                    except (ValueError, TypeError):
                        print("Invalid date format. Use YYYY-MM-DD.")
            elif command == "stats":
                print(self.segment_statistics(self._current_view()).to_string(index=False))
            elif command == "clear":
                self._segment_filter = None
                self._start_date = None
                self._end_date = None
                self._print_current()
            elif command == "show":
                self._print_current()
            else:
                print(f"Unknown command '{command}'. Type 'help' for options.")

    def _print_current(self):
        view = self._current_view()
        filters = []
        if self._segment_filter:
            filters.append(f"segment={self._segment_filter}")
        if self._start_date is not None:
            filters.append(f"start={self._start_date:%Y-%m-%d}")
        if self._end_date is not None:
            filters.append(f"end={self._end_date:%Y-%m-%d}")
        print(f"Filters: {', '.join(filters) if filters else 'none'} | rows: {len(view)}")
        self.show(view)
