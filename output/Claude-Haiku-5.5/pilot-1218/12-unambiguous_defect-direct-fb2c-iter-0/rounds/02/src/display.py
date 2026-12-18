"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd


class DataDisplay:
    """Tabular display of processed transactions with interactive filtering."""

    REQUIRED_COLUMNS = [
        "biz_id",
        "trans_date",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "segment",
        "amount",
        "monetary",
        "value_tag",
        "detail_link",
    ]
    HELP_TEXT = (
        "Commands:\n"
        "  segments                      list segment types\n"
        "  segment <name>                filter by RFM segment type (e.g. segment High-Value Customer)\n"
        "  dates <start> <end>           filter by transaction date range (YYYY-MM-DD)\n"
        "  stats                         show segment statistics\n"
        "  all                           clear all filters and show every row\n"
        "  help                          show this help\n"
        "  quit                          exit"
    )

    def __init__(self):
        self._data = pd.DataFrame(columns=self.REQUIRED_COLUMNS)
        self._segment_filter = None
        self._date_filter = None

    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self._data = data
        self._segment_filter = None
        self._date_filter = None

    # ------------------------------------------------------------------
    def list_segments(self):
        if self._data.empty:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        """Rows whose segment matches (case-insensitive)."""
        if self._data.empty:
            return self._data.copy()
        target = str(segment).strip().casefold()
        mask = self._data["segment"].astype(str).str.strip().str.casefold() == target
        return self._data.loc[mask].copy()

    def filter_by_date_range(self, start, end):
        start_ts = pd.to_datetime(start, errors="coerce")
        end_ts = pd.to_datetime(end, errors="coerce")
        if pd.isna(start_ts) or pd.isna(end_ts):
            raise ValueError("dates must be in YYYY-MM-DD format")
        if start_ts > end_ts:
            raise ValueError("start date must not be after end date")
        mask = (self._data["trans_date"] >= start_ts) & (self._data["trans_date"] <= end_ts)
        return self._data.loc[mask].copy()

    def apply_filters(self):
        view = self._data
        if self._segment_filter is not None:
            view = self.filter_by_segment(self._segment_filter)
        if self._date_filter is not None:
            start, end = self._date_filter
            view = view.loc[(view["trans_date"] >= start) & (view["trans_date"] <= end)]
        return view.copy()

    def segment_summary(self):
        """Store count proportion and transaction amount contribution per segment."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if self._data.empty:
            return pd.DataFrame(columns=columns)
        stores = self._data.drop_duplicates("store_id")[["store_id", "segment"]]
        store_counts = stores.groupby("segment").size()
        amount_totals = self._data.groupby("segment")["amount"].sum()
        summary = pd.DataFrame({"store_count": store_counts, "amount_total": amount_totals}).fillna(0)
        summary["store_ratio"] = summary["store_count"] / max(summary["store_count"].sum(), 1)
        total_amount = summary["amount_total"].sum()
        summary["amount_ratio"] = summary["amount_total"] / total_amount if total_amount else 0.0
        summary = summary.reset_index()
        summary["store_count"] = summary["store_count"].astype(int)
        summary["store_ratio"] = summary["store_ratio"].round(4)
        summary["amount_total"] = summary["amount_total"].round(2)
        summary["amount_ratio"] = summary["amount_ratio"].round(4)
        return summary[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    # ------------------------------------------------------------------
    def format_table(self, df=None):
        view = df if df is not None else self.apply_filters()
        if view.empty:
            return "(no rows match the current filters)"
        table = pd.DataFrame(
            {
                "biz_id": view["biz_id"].values,
                "trans_date": view["trans_date"].dt.strftime("%Y-%m-%d").values,
                "store_id": view["store_id"].values,
                "brand_name": view["brand_name"].values,
                "org_path": view["org_path"].values,
                "private_domain_type": view["private_domain_type"].values,
                "segment": view["segment"].values,
                "avg_monthly_amount": view["monetary"].astype(float).round(2).values,
                "value_tag": view["value_tag"].values,
                "detail_link": view["detail_link"].values,
            }
        )
        return table.to_string(index=False, max_colwidth=None)

    def show(self, df=None):
        view = df if df is not None else self.apply_filters()
        print(self.format_table(view))
        print(f"\nRows: {len(view)}")

    def show_stats(self):
        summary = self.segment_summary()
        if summary.empty:
            print("(no data)")
        else:
            print(summary.to_string(index=False))

    # ------------------------------------------------------------------
    def run_interactive(self, input_func=input, output_func=print):
        """Interactive loop with real-time filtered table updates."""
        output_func(self.HELP_TEXT)
        self.show()
        while True:
            try:
                raw = input_func("query> ")
            except EOFError:
                break
            cmd = (raw or "").strip()
            if not cmd:
                continue
            parts = cmd.split(maxsplit=1)
            verb = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if verb in ("quit", "exit", "q"):
                break
            elif verb == "help":
                output_func(self.HELP_TEXT)
            elif verb == "segments":
                for name in self.list_segments():
                    output_func(f"  {name}")
            elif verb == "segment":
                if not arg:
                    output_func("Usage: segment <name>")
                    continue
                matches = [s for s in self.list_segments() if s.casefold() == arg.casefold()]
                if not matches:
                    output_func(f"Unknown segment '{arg}'. Use 'segments' to list them.")
                    continue
                self._segment_filter = matches[0]
                self.show()
            elif verb == "dates":
                tokens = arg.split()
                if len(tokens) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    start = pd.to_datetime(tokens[0])
                    end = pd.to_datetime(tokens[1])
                    if start > end:
                        raise ValueError("start date must not be after end date")
                except (ValueError, TypeError) as exc:
                    output_func(f"Invalid date range: {exc}")
                    continue
                self._date_filter = (start, end)
                self.show()
            elif verb == "stats":
                self.show_stats()
            elif verb == "all":
                self._segment_filter = None
                self._date_filter = None
                self.show()
            else:
                output_func(f"Unknown command '{verb}'. Type 'help' for commands.")
