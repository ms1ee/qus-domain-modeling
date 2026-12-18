"""Command-line display and interactive query for processed store analytics."""

import sys

import pandas as pd

SEGMENT_OPTIONS = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]


class DataDisplay:
    """Shows processed data as a table and supports interactive filtering."""

    TABLE_COLUMNS = [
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

    def __init__(self):
        self._df = pd.DataFrame()
        self._segment_filter = None
        self._date_range = None

    # ------------------------------------------------------------ loading
    def load_processed_data(self, df):
        if df is None or df.empty:
            print("No processed data to display.")
            self._df = pd.DataFrame()
            return

        self._df = df.copy()
        if "trans_date" in self._df.columns:
            self._df["trans_date"] = pd.to_datetime(self._df["trans_date"], errors="coerce")
        self._segment_filter = None
        self._date_range = None
        self._run_interactive()

    # ----------------------------------------------------------- filtering
    def _filtered_view(self):
        view = self._df
        if self._segment_filter:
            target = self._segment_filter.lower()
            view = view[view["segment"].astype(str).str.lower() == target]
        if self._date_range:
            start, end = self._date_range
            view = view[view["trans_date"].between(start, end)]
        return view.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)

    # ------------------------------------------------------------ render
    def _render(self):
        view = self._filtered_view()
        seg_text = self._segment_filter or "All"
        if self._date_range:
            date_text = f"{self._date_range[0]:%Y-%m-%d} ~ {self._date_range[1]:%Y-%m-%d}"
        else:
            date_text = "All"
        print()
        print(f"Segment filter: {seg_text} | Date range: {date_text} | Rows: {len(view)}")

        if view.empty:
            print("No rows match the current filters.")
            return

        table = pd.DataFrame(index=view.index)
        for column in self.TABLE_COLUMNS:
            if column not in view.columns:
                continue
            col = view[column]
            if column == "trans_date":
                col = pd.to_datetime(col).dt.strftime("%Y-%m-%d")
            elif column == "monetary":
                col = col.astype(float).round(2)
            table[column] = col
        print(table.to_string(index=False))

    def _segment_statistics(self):
        df = self._df
        if df.empty or "segment" not in df.columns:
            print("No segment data available.")
            return
        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum()) if "amount" in df.columns else 0.0

        rows = []
        for segment, grp in df.groupby("segment"):
            store_count = grp["store_id"].nunique()
            amount = float(grp["amount"].sum()) if "amount" in grp.columns else 0.0
            rows.append(
                {
                    "segment": segment,
                    "store_count": store_count,
                    "store_proportion_pct": round(store_count / total_stores * 100, 2) if total_stores else 0.0,
                    "amount": round(amount, 2),
                    "amount_contribution_pct": round(amount / total_amount * 100, 2) if total_amount else 0.0,
                }
            )
        stats = pd.DataFrame(rows).sort_values("store_proportion_pct", ascending=False)
        print()
        print("Segment statistics (all loaded data):")
        print(stats.to_string(index=False))

    def _print_help(self):
        print()
        print("Commands:")
        print("  segment <name>            filter by RFM segment type (e.g. segment High-Value Customer)")
        print("  date <YYYY-MM-DD> <YYYY-MM-DD>   filter by transaction date range")
        print("  reset                     clear all filters")
        print("  stats                     show segment proportions and amount contribution")
        print("  help                      show this help")
        print("  quit                      exit")
        print("Segment types: " + "; ".join(SEGMENT_OPTIONS))

    # ------------------------------------------------------- interaction
    @staticmethod
    def _interactive_available():
        try:
            return sys.stdin is not None and sys.stdin.isatty()
        except (AttributeError, ValueError, OSError):
            return False

    def _run_interactive(self):
        self._render()
        if not self._interactive_available():
            # Non-interactive environment: show the table once and return.
            return
        self._print_help()
        while True:
            try:
                raw = input("query> ").strip()
            except (EOFError, KeyboardInterrupt, OSError):
                print()
                break

            if not raw:
                continue
            parts = raw.split(maxsplit=1)
            command = parts[0].lower()
            argument = parts[1].strip() if len(parts) > 1 else ""

            if command in ("quit", "exit", "q"):
                break
            elif command == "segment":
                if not argument:
                    print("Please provide a segment name.")
                    continue
                known = {s.lower(): s for s in self._df["segment"].dropna().unique()} if "segment" in self._df else {}
                self._segment_filter = known.get(argument.lower(), argument)
                self._render()
            elif command == "date":
                tokens = argument.split()
                if len(tokens) != 2:
                    print("Usage: date <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    start = pd.to_datetime(tokens[0])
                    end = pd.to_datetime(tokens[1])
                except (ValueError, TypeError):
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if start > end:
                    start, end = end, start
                self._date_range = (start, end)
                self._render()
            elif command == "reset":
                self._segment_filter = None
                self._date_range = None
                self._render()
            elif command == "stats":
                self._segment_statistics()
            elif command == "help":
                self._print_help()
            else:
                print(f"Unknown command: {command}. Type 'help' for options.")
