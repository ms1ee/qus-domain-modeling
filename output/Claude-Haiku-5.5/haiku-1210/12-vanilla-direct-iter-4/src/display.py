"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd


class DataDisplay:
    """Renders processed results as tables and supports interactive filtering."""

    REQUIRED_COLUMNS = [
        "biz_id", "trans_date", "store_id", "brand_name", "org_path",
        "private_domain_type", "segment", "monetary", "value_tag", "git_repo",
    ]
    TABLE_COLUMNS = [
        "biz_id", "trans_date", "store_id", "brand_name", "org_path",
        "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
    ]

    def __init__(self):
        self._df = None

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        if "detail_link" not in data.columns:
            data["detail_link"] = self._build_links(data)
        data = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        self._df = data.reset_index(drop=True)

    @staticmethod
    def _build_links(data):
        dates = pd.to_datetime(data["trans_date"]).dt.strftime("%Y-%m-%d")
        return [
            f"repo://{repo}/detail?store_id={sid}&date={d}"
            for repo, sid, d in zip(data["git_repo"], data["store_id"], dates)
        ]

    def _check_loaded(self):
        if self._df is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    # ------------------------------------------------------------------ #
    # Table rendering
    # ------------------------------------------------------------------ #
    def build_table(self, df=None):
        self._check_loaded()
        source = self._df if df is None else df
        table = source.copy()
        if "detail_link" not in table.columns:
            table["detail_link"] = self._build_links(table)
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        return table[self.TABLE_COLUMNS].reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "(no records)"
        return table.to_string(index=False, max_colwidth=None)

    def print_table(self, df=None):
        print(self.render_table(df))

    def print_segment_statistics(self, stats_df):
        if stats_df is None or stats_df.empty:
            print("(no segment statistics)")
            return
        view = stats_df.copy()
        view["store_ratio"] = (view["store_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_ratio"] = (view["amount_ratio"] * 100).round(2).astype(str) + "%"
        view["amount_total"] = view["amount_total"].round(2)
        print(view.to_string(index=False))

    # ------------------------------------------------------------------ #
    # Filtering
    # ------------------------------------------------------------------ #
    def filter_by_segment(self, segment):
        self._check_loaded()
        target = str(segment).strip().lower()
        mask = self._df["segment"].astype(str).str.strip().str.lower() == target
        return self._df[mask].reset_index(drop=True)

    def filter_by_date_range(self, start, end):
        self._check_loaded()
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if start_ts > end_ts:
            raise ValueError("start date is after end date")
        dates = self._df["trans_date"]
        mask = (dates >= start_ts) & (dates <= end_ts)
        return self._df[mask].reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Interactive query
    # ------------------------------------------------------------------ #
    HELP_TEXT = (
        "Commands:\n"
        "  show                        show the current result table\n"
        "  all                         reset filters and show all records\n"
        "  segments                    show segment statistics (or segment list)\n"
        "  segment <name>              filter by segment, e.g. segment High-Value Customer\n"
        "  dates <start> <end>         filter by transaction date range (YYYY-MM-DD)\n"
        "  help                        show this help\n"
        "  quit                        exit"
    )

    def run_interactive(self, stats_df=None):
        self._check_loaded()
        print(self.HELP_TEXT)
        current = self._df
        self.print_table(current)

        while True:
            try:
                line = input("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue

            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                print(self.HELP_TEXT)
            elif cmd in ("all", "reset"):
                current = self._df
                self.print_table(current)
            elif cmd == "show":
                self.print_table(current)
            elif cmd == "segments":
                if stats_df is not None and not stats_df.empty:
                    self.print_segment_statistics(stats_df)
                else:
                    names = self._df["segment"].drop_duplicates().tolist()
                    print("Segments: " + ", ".join(str(n) for n in names))
            elif cmd == "segment":
                if not arg:
                    print("Usage: segment <name>")
                    continue
                current = self.filter_by_segment(arg)
                print(f"{len(current)} row(s) match segment '{arg}'.")
                self.print_table(current)
            elif cmd == "dates":
                date_parts = arg.split()
                if len(date_parts) != 2:
                    print("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    current = self.filter_by_date_range(date_parts[0], date_parts[1])
                except (ValueError, TypeError) as exc:
                    print(f"Invalid date range: {exc}")
                    continue
                print(f"{len(current)} row(s) in range.")
                self.print_table(current)
            else:
                print(f"Unknown command: {cmd}. Type 'help' for usage.")
