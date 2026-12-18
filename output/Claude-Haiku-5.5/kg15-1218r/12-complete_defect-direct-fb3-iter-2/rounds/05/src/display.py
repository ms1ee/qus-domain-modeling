"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd


DISPLAY_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
]

DISPLAY_RENAME = {
    "monetary": "avg_monthly_amount",
    "segment": "rfm_segment",
    "detail_link": "Data Detail Link",
}


class DataDisplay:
    """Presents processed data as tables and supports interactive queries."""

    def __init__(self):
        self.df = None

    def load_processed_data(self, df):
        data = df.copy() if df is not None else pd.DataFrame(columns=DISPLAY_COLUMNS)
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self.df = data

    def _require_loaded(self):
        if self.df is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    def format_table(self, df=None):
        """Return the display table organized by biz_id and trans_date."""
        self._require_loaded()
        source = self.df if df is None else df
        if source.empty:
            return pd.DataFrame(columns=[DISPLAY_RENAME.get(c, c) for c in DISPLAY_COLUMNS])

        table = source.copy()
        for col in DISPLAY_COLUMNS:
            if col not in table.columns:
                table[col] = None
        table = table.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        table = table[DISPLAY_COLUMNS].rename(columns=DISPLAY_RENAME)
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        return table

    def show_table(self, df=None):
        table = self.format_table(df)
        if table.empty:
            print("No records to display.")
            return
        print(table.to_string(index=False))

    def filter_by_segment(self, segment):
        self._require_loaded()
        if self.df.empty:
            return self.df.copy()
        mask = self.df["segment"].astype(str).str.lower() == str(segment).strip().lower()
        return self.df[mask].copy()

    def filter_by_date_range(self, start, end):
        self._require_loaded()
        if self.df.empty:
            return self.df.copy()
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        dates = pd.to_datetime(self.df["trans_date"])
        mask = (dates >= start_ts) & (dates <= end_ts)
        return self.df[mask].copy()

    def segment_statistics(self):
        """Store count and transaction amount contribution proportions per segment."""
        self._require_loaded()
        columns = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        if self.df.empty:
            return pd.DataFrame(columns=columns)

        total_stores = self.df["store_id"].nunique()
        total_amount = float(self.df["amount"].sum())
        rows = []
        for seg, sub in self.df.groupby("segment"):
            store_count = sub["store_id"].nunique()
            amount_sum = float(sub["amount"].sum())
            rows.append({
                "segment": seg,
                "store_count": int(store_count),
                "store_ratio": round(store_count / total_stores, 4) if total_stores else 0.0,
                "amount_sum": round(amount_sum, 2),
                "amount_ratio": round(amount_sum / total_amount, 4) if total_amount else 0.0,
            })
        return pd.DataFrame(rows, columns=columns).sort_values(
            "store_count", ascending=False
        ).reset_index(drop=True)

    def print_help(self):
        print("Commands:")
        print("  all                          show all records")
        print("  segment <name>               filter by segment type, e.g. segment High-Value Customer")
        print("  date <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range (inclusive)")
        print("  stats                        show segment statistics")
        print("  help                         show this help")
        print("  quit                         exit")

    def interactive(self):
        """Run an interactive query loop on the command line."""
        self._require_loaded()
        self.print_help()
        while True:
            try:
                raw = input("\nquery> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not raw:
                continue
            parts = raw.split()
            cmd = parts[0].lower()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                self.print_help()
            elif cmd == "all":
                self.show_table()
            elif cmd == "segment":
                name = raw[len(parts[0]):].strip()
                if not name:
                    print("Please provide a segment name.")
                    continue
                result = self.filter_by_segment(name)
                print(f"Matched {len(result)} records.")
                self.show_table(result)
            elif cmd == "date":
                if len(parts) != 3:
                    print("Usage: date <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    result = self.filter_by_date_range(parts[1], parts[2])
                except (ValueError, TypeError):
                    print("Invalid date format. Use YYYY-MM-DD.")
                    continue
                print(f"Matched {len(result)} records.")
                self.show_table(result)
            elif cmd == "stats":
                stats = self.segment_statistics()
                if stats.empty:
                    print("No records to summarize.")
                else:
                    print(stats.to_string(index=False))
            else:
                print(f"Unknown command: {cmd}. Type 'help' for options.")
