"""Command-line display and interactive query of processed store data."""

import pandas as pd


class DataDisplay:
    COLUMN_LABELS = {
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
    DISPLAY_COLUMNS = list(COLUMN_LABELS.keys())
    REQUIRED_COLUMNS = DISPLAY_COLUMNS + ["amount"]

    def __init__(self):
        self._data = None
        self._filtered = None
        self._segment_filter = None
        self._date_start = None
        self._date_end = None

    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("No processed data provided")
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self._data = data
        self._segment_filter = None
        self._date_start = None
        self._date_end = None
        self._apply_filters()

    def _apply_filters(self):
        if self._data is None:
            self._filtered = None
            return
        view = self._data
        if self._segment_filter is not None:
            view = view[view["segment"] == self._segment_filter]
        if self._date_start is not None:
            view = view[view["trans_date"] >= self._date_start]
        if self._date_end is not None:
            view = view[view["trans_date"] <= self._date_end]
        self._filtered = view.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    def segment_names(self):
        if self._data is None:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        """Filter by segment type (case-insensitive). None or '' clears the filter."""
        if segment is None or str(segment).strip() == "":
            self._segment_filter = None
        else:
            matches = [s for s in self.segment_names() if s.lower() == str(segment).strip().lower()]
            if not matches:
                raise ValueError(f"Unknown segment: {segment}. Known: {self.segment_names()}")
            self._segment_filter = matches[0]
        self._apply_filters()
        return self._filtered.copy()

    def filter_by_date_range(self, start=None, end=None):
        """Filter transactions by inclusive date range. None clears the bound."""
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        self._date_start = start_ts
        self._date_end = end_ts
        self._apply_filters()
        return self._filtered.copy()

    def reset_filters(self):
        self._segment_filter = None
        self._date_start = None
        self._date_end = None
        self._apply_filters()
        return self._filtered.copy() if self._filtered is not None else None

    def segment_statistics(self):
        """Store-count and amount-contribution proportion per segment (all loaded data)."""
        if self._data is None or self._data.empty:
            return pd.DataFrame(
                columns=["segment", "store_count", "store_pct", "amount_total", "amount_pct"]
            )
        df = self._data
        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())

        store_counts = df.groupby("segment")["store_id"].nunique()
        amount_sums = df.groupby("segment")["amount"].sum()
        stats = pd.DataFrame(
            {
                "store_count": store_counts,
                "store_pct": store_counts / total_stores * 100.0,
                "amount_total": amount_sums,
                "amount_pct": (amount_sums / total_amount * 100.0) if total_amount else 0.0,
            }
        ).reset_index()
        stats["store_pct"] = stats["store_pct"].round(2)
        stats["amount_pct"] = stats["amount_pct"].round(2)
        stats["amount_total"] = stats["amount_total"].round(2)
        return stats

    # ------------------------------------------------------------------ #
    def format_table(self, df=None):
        source = self._filtered if df is None else df
        if source is None or source.empty:
            return "No records to display."
        view = source.sort_values(["biz_id", "trans_date"])[self.DISPLAY_COLUMNS].copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = pd.to_numeric(view["monetary"], errors="coerce").round(2)
        view = view.rename(columns=self.COLUMN_LABELS)
        return view.to_string(index=False)

    def show_table(self, df=None):
        print(self.format_table(df))

    def _print_filter_state(self):
        seg = self._segment_filter or "ALL"
        start = self._date_start.strftime("%Y-%m-%d") if self._date_start is not None else "-"
        end = self._date_end.strftime("%Y-%m-%d") if self._date_end is not None else "-"
        rows = 0 if self._filtered is None else len(self._filtered)
        print(f"[filters] segment={seg} | date={start} .. {end} | rows={rows}")

    @staticmethod
    def _print_help():
        print("Commands:")
        print("  show                     - show the current filtered table")
        print("  segments                 - list segment types")
        print("  stats                    - segment store/amount proportions")
        print("  segment <name>           - filter by segment type (no name clears it)")
        print("  date <start> <end>       - filter by date range YYYY-MM-DD (no args clears it)")
        print("  reset                    - clear all filters")
        print("  help                     - show this help")
        print("  quit                     - exit")

    def run_interactive(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded")
        self._print_help()
        self._print_filter_state()
        self.show_table()

        while True:
            try:
                raw = input("\nquery> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not raw:
                continue

            cmd, _, arg = raw.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    self._print_help()
                    continue
                elif cmd == "segments":
                    for name in self.segment_names():
                        print(f"  - {name}")
                    continue
                elif cmd == "stats":
                    print(self.segment_statistics().to_string(index=False))
                    continue
                elif cmd == "show":
                    pass
                elif cmd == "segment":
                    self.filter_by_segment(arg if arg else None)
                elif cmd == "date":
                    parts = arg.split()
                    if len(parts) == 0:
                        self.filter_by_date_range(None, None)
                    elif len(parts) == 2:
                        self.filter_by_date_range(parts[0], parts[1])
                    else:
                        print("Usage: date <start YYYY-MM-DD> <end YYYY-MM-DD>")
                        continue
                elif cmd == "reset":
                    self.reset_filters()
                else:
                    print(f"Unknown command: {cmd}. Type 'help' for usage.")
                    continue
            except ValueError as exc:
                print(f"Error: {exc}")
                continue

            self._print_filter_state()
            self.show_table()
