"""Command-line tabular display and interactive query of processed results."""

import pandas as pd

from data_processor import DataProcessor


class DataDisplay:
    """Presents processed high-value store data in tables and supports queries."""

    COLUMN_LABELS = {
        "biz_id": "Business Group",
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

    def __init__(self):
        self.df = pd.DataFrame()

    def load_processed_data(self, df):
        data = df.copy() if df is not None else pd.DataFrame()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self.df = data

    # ----------------------------------------------------------- table building
    def build_table(self, df=None):
        data = self.df if df is None else df
        if data is None or data.empty:
            return pd.DataFrame(columns=list(self.COLUMN_LABELS.values()))

        cols = [c for c in self.COLUMN_LABELS if c in data.columns]
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
        table = data[cols].copy()
        if sort_cols:
            table = table.sort_values(sort_cols, kind="mergesort")
        if "trans_date" in table.columns:
            table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns=self.COLUMN_LABELS)
        return table.reset_index(drop=True)

    # ----------------------------------------------------------------- queries
    def filter_by_segment(self, segment, df=None):
        data = self.df if df is None else df
        if data.empty or "segment" not in data.columns:
            return data.iloc[0:0]
        mask = data["segment"].str.lower() == str(segment).strip().lower()
        return data[mask]

    def filter_by_date_range(self, start, end, df=None):
        data = self.df if df is None else df
        if data.empty or "trans_date" not in data.columns:
            return data.iloc[0:0]
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        mask = (data["trans_date"] >= start_ts) & (data["trans_date"] <= end_ts)
        return data[mask]

    def available_segments(self):
        if self.df.empty or "segment" not in self.df.columns:
            return []
        return sorted(self.df["segment"].dropna().unique().tolist())

    # ----------------------------------------------------------------- output
    def show_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            print("No records match the current query.")
            return
        with pd.option_context(
            "display.max_columns", None,
            "display.width", 250,
            "display.max_colwidth", None,
        ):
            print(table.to_string(index=False))
        print(f"\nRows: {len(table)}")

    def show_segment_statistics(self, df=None):
        data = self.df if df is None else df
        stats = DataProcessor.segment_statistics(data)
        if stats.empty:
            print("No segment statistics available.")
            return
        display_stats = stats.copy()
        display_stats["store_ratio"] = (display_stats["store_ratio"] * 100).round(2).astype(str) + "%"
        display_stats["amount_ratio"] = (display_stats["amount_ratio"] * 100).round(2).astype(str) + "%"
        display_stats["amount_total"] = display_stats["amount_total"].round(2)
        with pd.option_context("display.max_columns", None, "display.width", 250):
            print(display_stats.to_string(index=False))

    def _print_help(self):
        print("Commands:")
        print("  all                              show all records")
        print("  segment <segment name>           filter by RFM segment type")
        print("  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range")
        print("  stats                            show segment statistics")
        print("  help                             show this help")
        print("  quit                             exit")
        segments = self.available_segments()
        if segments:
            print("Available segments:")
            for seg in segments:
                print(f"  - {seg}")

    # ------------------------------------------------------------- interaction
    def run_interactive(self, input_func=input):
        print("High-Value Store Operations Analytics")
        self._print_help()
        current = self.df
        self.show_table(current)

        while True:
            try:
                line = input_func("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if line is None:
                break
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                self._print_help()
            elif cmd == "all":
                current = self.df
                self.show_table(current)
            elif cmd == "segment":
                name = line[len(parts[0]):].strip()
                if not name:
                    print("Usage: segment <segment name>")
                    continue
                current = self.filter_by_segment(name)
                self.show_table(current)
            elif cmd == "dates":
                if len(parts) != 3:
                    print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    current = self.filter_by_date_range(parts[1], parts[2])
                except (ValueError, TypeError):
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                self.show_table(current)
            elif cmd == "stats":
                self.show_segment_statistics()
            else:
                print(f"Unknown command: {parts[0]}. Type 'help' for usage.")
