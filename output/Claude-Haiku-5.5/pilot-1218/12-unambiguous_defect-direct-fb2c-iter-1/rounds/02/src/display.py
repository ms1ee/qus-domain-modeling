"""Command-line tabular display, drill-down links and interactive querying."""

import pandas as pd


class DataDisplay:
    """Shows processed transactions in table form and supports interactive filtering."""

    REQUIRED_COLUMNS = [
        "biz_id",
        "trans_date",
        "store_id",
        "segment",
        "amount",
        "monetary",
        "value_tag",
        "detail_link",
    ]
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

    HELP_TEXT = (
        "Commands:\n"
        "  list                       show current view\n"
        "  types                      list segment types\n"
        "  segments                   segment statistics (store and amount proportions)\n"
        "  segment <name>             filter by segment type, e.g. segment High-Value Customer\n"
        "  dates <start> <end>        filter by transaction date range (YYYY-MM-DD)\n"
        "  reset                      clear all filters\n"
        "  help                       show this help\n"
        "  quit                       exit"
    )

    def __init__(self):
        self._df = pd.DataFrame(columns=self.REQUIRED_COLUMNS)
        self._segment_filter = None
        self._date_range = None

    # ------------------------------------------------------------- loading
    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        if df is None or not isinstance(df, pd.DataFrame):
            raise ValueError("processed data must be a pandas DataFrame")
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        if "brand_name" not in data.columns:
            data["brand_name"] = ""
        if "org_path" not in data.columns:
            data["org_path"] = ""
        if "private_domain_type" not in data.columns:
            data["private_domain_type"] = ""
        data["avg_monthly_amount"] = data["monetary"]
        data = data.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self._df = data
        self._segment_filter = None
        self._date_range = None

    # ------------------------------------------------------------- queries
    def get_segment_types(self):
        if self._df.empty:
            return []
        return sorted(self._df["segment"].dropna().unique().tolist())

    def segment_statistics(self):
        """Store count and transaction amount proportions per segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if self._df.empty:
            return pd.DataFrame(columns=columns)
        total_stores = self._df["store_id"].nunique()
        total_amount = self._df["amount"].sum()
        rows = []
        for seg, grp in self._df.groupby("segment"):
            store_count = grp["store_id"].nunique()
            amount_total = grp["amount"].sum()
            rows.append(
                {
                    "segment": seg,
                    "store_count": int(store_count),
                    "store_ratio": round(store_count / total_stores, 4) if total_stores else 0.0,
                    "amount_total": round(float(amount_total), 2),
                    "amount_ratio": round(float(amount_total / total_amount), 4) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns).sort_values("store_count", ascending=False).reset_index(drop=True)

    def filter_by_segment(self, segment):
        """Filter the view by segment type (case-insensitive exact match)."""
        if segment is None or str(segment).strip() == "":
            self._segment_filter = None
        else:
            name = str(segment).strip()
            matches = [s for s in self.get_segment_types() if s.lower() == name.lower()]
            if not matches:
                raise ValueError(f"unknown segment type '{name}'. Available: {self.get_segment_types()}")
            self._segment_filter = matches[0]
        return self.current_view()

    def filter_by_date_range(self, start, end):
        """Filter the view by inclusive transaction date range."""
        if start is None or end is None:
            self._date_range = None
            return self.current_view()
        start_ts = pd.to_datetime(start, errors="coerce")
        end_ts = pd.to_datetime(end, errors="coerce")
        if pd.isna(start_ts) or pd.isna(end_ts):
            raise ValueError("dates must be in YYYY-MM-DD format")
        if start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self._date_range = (start_ts, end_ts)
        return self.current_view()

    def reset_filters(self):
        self._segment_filter = None
        self._date_range = None
        return self.current_view()

    def current_view(self):
        view = self._df
        if self._segment_filter is not None:
            view = view[view["segment"] == self._segment_filter]
        if self._date_range is not None:
            start_ts, end_ts = self._date_range
            view = view[(view["trans_date"] >= start_ts) & (view["trans_date"] <= end_ts)]
        return view.copy()

    # ----------------------------------------------------------- rendering
    def render_table(self, df=None):
        """Render records (default: current view) as a text table with detail links."""
        if df is None:
            df = self.current_view()
        if df.empty:
            return "No records."
        cols = [c for c in self.DISPLAY_COLUMNS if c in df.columns]
        table = df[cols].copy()
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        if "avg_monthly_amount" in table.columns:
            table["avg_monthly_amount"] = table["avg_monthly_amount"].astype(float).round(2)
        return table.to_string(index=False, max_colwidth=80)

    def render_frame(self, df):
        if df is None or df.empty:
            return "No records."
        return df.to_string(index=False, max_colwidth=60)

    # -------------------------------------------------------------- CLI loop
    def run_interactive(self, input_func=input, output_func=print):
        out = output_func
        out(self.HELP_TEXT)
        out(self.render_table(self.current_view()))
        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                out("")
                break
            if not line:
                continue
            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                out(self.HELP_TEXT)
            elif cmd == "list":
                out(self.render_table(self.current_view()))
            elif cmd == "types":
                out("\n".join(self.get_segment_types()) or "No segment types.")
            elif cmd == "segments":
                out(self.render_frame(self.segment_statistics()))
            elif cmd == "segment":
                if not arg:
                    out("Usage: segment <name>")
                    continue
                try:
                    view = self.filter_by_segment(arg)
                except ValueError as exc:
                    out(str(exc))
                    continue
                out(f"{len(view)} row(s) match segment '{self._segment_filter}'.")
                out(self.render_table(view))
            elif cmd == "dates":
                parts = arg.split()
                if len(parts) != 2:
                    out("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    view = self.filter_by_date_range(parts[0], parts[1])
                except ValueError as exc:
                    out(str(exc))
                    continue
                out(f"{len(view)} row(s) between {parts[0]} and {parts[1]}.")
                out(self.render_table(view))
            elif cmd == "reset":
                view = self.reset_filters()
                out(self.render_table(view))
            else:
                out(f"Unknown command: {cmd}. Type 'help' for usage.")
