"""Command-line display and interactive querying of processed store data."""

import pandas as pd

from data_processor import SEGMENT_NAMES


class DataDisplay:
    """Presents processed results in tabular form and supports interactive filtering."""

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
        "detail_path",
        "data_detail_link",
    ]

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        """Load the DataFrame produced by DataProcessor.process_all()."""
        if df is None:
            raise ValueError("processed data is None")
        required = ["biz_id", "trans_date", "store_id", "brand_name", "org_path",
                    "private_domain_type", "segment", "monetary", "value_tag",
                    "git_repo", "detail_link"]
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        self.data = df.copy()
        self.data["trans_date"] = pd.to_datetime(self.data["trans_date"])
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def build_table(self, df=None):
        """Build the display table with the required columns."""
        if df is None:
            df = self._require_data()
        if len(df) == 0:
            return pd.DataFrame(columns=self.TABLE_COLUMNS)

        d = df.sort_values(["biz_id", "trans_date"], kind="mergesort")
        date_str = pd.to_datetime(d["trans_date"]).dt.strftime("%Y-%m-%d")
        table = pd.DataFrame(
            {
                "biz_id": d["biz_id"].values,
                "trans_date": date_str.values,
                "store_id": d["store_id"].values,
                "brand_name": d["brand_name"].values,
                "org_path": d["org_path"].values,
                "private_domain_type": d["private_domain_type"].values,
                "segment": d["segment"].values,
                "avg_monthly_amount": pd.to_numeric(d["monetary"]).round(2).values,
                "value_tag": d["value_tag"].values,
                "detail_path": (
                    "repo://" + d["git_repo"].astype(str).values
                    + "/" + d["store_id"].astype(str).values
                    + "?date=" + date_str.values
                ),
                "data_detail_link": d["detail_link"].values,
            }
        )
        return table[self.TABLE_COLUMNS].reset_index(drop=True)

    def filter_by_segment(self, df, segment):
        """Keep rows whose segment equals the given segment type."""
        if segment is None:
            return df
        return df[df["segment"] == segment]

    def filter_by_date_range(self, df, start=None, end=None):
        """Keep rows whose trans_date lies within [start, end] (inclusive)."""
        result = df
        if start is not None:
            result = result[result["trans_date"] >= pd.to_datetime(start)]
        if end is not None:
            result = result[result["trans_date"] <= pd.to_datetime(end)]
        return result

    def apply_filters(self):
        """Apply the currently stored filters to the loaded data."""
        df = self._require_data()
        df = self.filter_by_segment(df, self.segment_filter)
        df = self.filter_by_date_range(df, self.start_date, self.end_date)
        return df

    def segment_statistics(self, df=None):
        """Store count proportion and transaction amount contribution per segment."""
        if df is None:
            df = self._require_data()
        columns = ["segment", "store_count", "store_count_proportion",
                   "amount_sum", "amount_contribution_proportion"]
        if len(df) == 0:
            return pd.DataFrame(columns=columns)

        stores = df.drop_duplicates(subset=["store_id"])[["store_id", "segment"]]
        store_counts = stores.groupby("segment").size()
        total_stores = store_counts.sum()

        amounts = pd.to_numeric(df["amount"]).groupby(df["segment"]).sum()
        total_amount = amounts.sum()

        rows = []
        for seg in SEGMENT_NAMES:
            count = int(store_counts.get(seg, 0))
            amt = float(amounts.get(seg, 0.0))
            rows.append(
                {
                    "segment": seg,
                    "store_count": count,
                    "store_count_proportion": round(count / total_stores, 4) if total_stores else 0.0,
                    "amount_sum": round(amt, 2),
                    "amount_contribution_proportion":
                        round(amt / total_amount, 4) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def render(self, df):
        """Return the table as a printable string."""
        table = self.build_table(df)
        if len(table) == 0:
            return "No matching records."
        return table.to_string(index=False)

    def print_table(self, df=None):
        """Print the table of the given (or currently filtered) data."""
        if df is None:
            df = self.apply_filters()
        print(self.render(df))
        print(f"\nRows: {len(df)}")

    def _describe_filters(self):
        seg = self.segment_filter if self.segment_filter else "ALL"
        start = self.start_date if self.start_date else "-"
        end = self.end_date if self.end_date else "-"
        return f"segment={seg} | start={start} | end={end}"

    def _resolve_segment(self, token):
        token = token.strip()
        if token.isdigit():
            n = int(token)
            if 1 <= n <= len(SEGMENT_NAMES):
                return SEGMENT_NAMES[n - 1]
            return None
        for name in SEGMENT_NAMES:
            if name.lower() == token.lower():
                return name
        return None

    def _print_help(self):
        print("Commands:")
        print("  segments                    list segment types")
        print("  segment <name|number>       filter by segment type")
        print("  dates <start> <end>         filter by date range (YYYY-MM-DD, '-' to clear)")
        print("  stats                       show segment statistics for current filters")
        print("  show                        show table with current filters")
        print("  reset                       clear all filters")
        print("  help                        show this help")
        print("  quit                        exit")

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive loop for filtering and viewing the results."""
        self._require_data()
        output_func("Interactive query. Type 'help' for commands.")
        self.print_table(self.apply_filters())
        while True:
            try:
                line = input_func("\nquery> ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            if not line:
                continue
            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                self._print_help()
            elif cmd == "segments":
                for i, name in enumerate(SEGMENT_NAMES, start=1):
                    output_func(f"  {i}. {name}")
            elif cmd == "segment":
                if not arg or arg.lower() in ("all", "none", "-"):
                    self.segment_filter = None
                else:
                    resolved = self._resolve_segment(arg)
                    if resolved is None:
                        output_func(f"Unknown segment: {arg}")
                        continue
                    self.segment_filter = resolved
                self.print_table(self.apply_filters())
            elif cmd == "dates":
                dates = arg.split()
                if len(dates) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    start = None if dates[0] == "-" else pd.to_datetime(dates[0])
                    end = None if dates[1] == "-" else pd.to_datetime(dates[1])
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                self.start_date = start
                self.end_date = end
                self.print_table(self.apply_filters())
            elif cmd == "stats":
                output_func(self.segment_statistics(self.apply_filters()).to_string(index=False))
            elif cmd == "show":
                self.print_table(self.apply_filters())
            elif cmd == "reset":
                self.segment_filter = None
                self.start_date = None
                self.end_date = None
                self.print_table(self.apply_filters())
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
            output_func(f"[filters: {self._describe_filters()}]")

    def _require_data(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")
        return self.data
