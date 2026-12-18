"""Command-line display and interactive query for processed store data."""

import pandas as pd


class DataDisplay:
    """Tabular display of processed data with interactive filtering."""

    TABLE_COLUMNS = [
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

    SEGMENT_STAT_COLUMNS = [
        "segment",
        "store_count",
        "store_ratio",
        "amount_sum",
        "amount_ratio",
    ]

    HELP_TEXT = (
        "Commands:\n"
        "  segments                  show segment statistics (store and amount shares)\n"
        "  segment <name>            filter by segment type, e.g. segment High-Value Customer\n"
        "  dates <start> <end>       filter by trans_date range, format YYYY-MM-DD\n"
        "  reset                     clear all filters\n"
        "  show                      show the current filtered table\n"
        "  help                      show this help\n"
        "  quit                      exit"
    )

    def __init__(self):
        self._data = None
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        """Load processed data and display it as a table."""
        if df is None:
            raise ValueError("Processed data must not be None.")
        self._data = df.copy().reset_index(drop=True)
        self._segment = None
        self._start = None
        self._end = None
        print(self.render_table(self.filtered_data()))
        return None

    def filter_data(self, segment=None, start_date=None, end_date=None):
        """Return rows matching the segment type and/or trans_date range (inclusive)."""
        if self._data is None:
            return pd.DataFrame()
        df = self._data
        mask = pd.Series(True, index=df.index)
        if segment:
            mask &= df["segment"].astype(str).str.lower() == str(segment).strip().lower()
        if start_date is not None:
            mask &= df["trans_date"] >= pd.Timestamp(start_date)
        if end_date is not None:
            mask &= df["trans_date"] < pd.Timestamp(end_date) + pd.Timedelta(days=1)
        return df[mask]

    def filtered_data(self):
        return self.filter_data(self._segment, self._start, self._end)

    def render_table(self, df):
        if df is None or df.empty:
            return "No records to display."
        view = df.copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view = view.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        view["avg_monthly_amount"] = view["monetary"].round(2)
        columns = [c for c in self.TABLE_COLUMNS if c in view.columns]
        lines = [view[columns].to_string(index=False)]
        lines.append(f"\nRows: {len(view)}")
        return "\n".join(lines)

    def segment_statistics(self, df=None):
        """Store-count and transaction-amount proportions per segment type."""
        data = self._data if df is None else df
        if data is None or data.empty:
            return pd.DataFrame(columns=self.SEGMENT_STAT_COLUMNS)

        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        grp = data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_sum=("amount", "sum"),
        )
        grp["store_ratio"] = grp["store_count"] / total_stores if total_stores else 0.0
        grp["amount_ratio"] = grp["amount_sum"] / total_amount if total_amount else 0.0
        return grp.reset_index()[self.SEGMENT_STAT_COLUMNS]

    def render_segment_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No segment statistics available."
        view = stats.copy()
        view["store_ratio"] = (view["store_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_ratio"] = (view["amount_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_sum"] = view["amount_sum"].round(2)
        return view.to_string(index=False)

    def run_interactive(self, input_func=input):
        """Interactive query loop with segment and date-range filters."""
        if self._data is None:
            raise RuntimeError("No data loaded. Call load_processed_data() first.")

        print(self.HELP_TEXT)
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break

            parts = line.strip().split(maxsplit=1)
            if not parts:
                continue
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(self.HELP_TEXT)
            elif cmd == "segments":
                print(self.render_segment_statistics())
            elif cmd == "segment":
                if not arg:
                    print("Usage: segment <name>")
                else:
                    self._segment = arg
                    print(self.render_table(self.filtered_data()))
            elif cmd == "dates":
                tokens = arg.split()
                if len(tokens) != 2:
                    print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    start = pd.Timestamp(tokens[0])
                    end = pd.Timestamp(tokens[1])
                except ValueError:
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if start > end:
                    print("Start date must not be later than end date.")
                    continue
                self._start = start
                self._end = end
                print(self.render_table(self.filtered_data()))
            elif cmd == "reset":
                self._segment = None
                self._start = None
                self._end = None
                print(self.render_table(self.filtered_data()))
            elif cmd == "show":
                print(self.render_table(self.filtered_data()))
            else:
                print(f"Unknown command: {cmd}. Type 'help' for a list of commands.")
