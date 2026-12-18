"""Command-line display and interactive query of processed high-value store data."""

import pandas as pd


class DataDisplay:
    """Tabular display, segment statistics and interactive filtering."""

    COLUMN_LABELS = {
        "biz_id": "Business Group",
        "trans_date": "Transaction Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Path",
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "monetary": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }

    HELP_TEXT = (
        "Commands:\n"
        "  show                         - show all records\n"
        "  segments                     - show segment statistics\n"
        "  segment <name>               - filter by segment type (e.g. High-Value Customer)\n"
        "  dates <YYYY-MM-DD> <YYYY-MM-DD> - filter by transaction date range\n"
        "  reset                        - clear all filters\n"
        "  help                         - show this help\n"
        "  quit                         - exit"
    )

    def __init__(self):
        self.data = None
        self.filtered = None
        self.segment_filter = None
        self.date_filter = None

    def load_processed_data(self, df):
        if df is None:
            df = pd.DataFrame()
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self.data = data
        self.segment_filter = None
        self.date_filter = None
        self._apply_filters()

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def _apply_filters(self):
        if self.data is None:
            self.filtered = pd.DataFrame()
            return
        result = self.data
        if self.segment_filter is not None and "segment" in result.columns:
            result = result[result["segment"] == self.segment_filter]
        if self.date_filter is not None and "trans_date" in result.columns:
            start, end = self.date_filter
            result = result[(result["trans_date"] >= start) & (result["trans_date"] <= end)]
        self.filtered = result

    def filter_by_segment(self, segment_name):
        """Return True if the segment exists in the data and the filter was applied."""
        if self.data is None or "segment" not in self.data.columns:
            return False
        names = self.data["segment"].dropna().unique()
        match = None
        for name in names:
            if str(name).strip().lower() == str(segment_name).strip().lower():
                match = name
                break
        if match is None:
            return False
        self.segment_filter = match
        self._apply_filters()
        return True

    def filter_by_date_range(self, start, end):
        start_ts = pd.to_datetime(start, errors="coerce")
        end_ts = pd.to_datetime(end, errors="coerce")
        if pd.isna(start_ts) or pd.isna(end_ts) or start_ts > end_ts:
            return False
        self.date_filter = (start_ts, end_ts)
        self._apply_filters()
        return True

    def reset_filters(self):
        self.segment_filter = None
        self.date_filter = None
        self._apply_filters()

    def available_segments(self):
        if self.data is None or "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def segment_statistics(self):
        """Store count proportion and transaction amount contribution per segment."""
        columns = ["segment", "store_count", "store_count_proportion", "amount_sum", "amount_contribution_proportion"]
        if self.data is None or self.data.empty or "segment" not in self.data.columns:
            return pd.DataFrame(columns=columns)

        data = self.data.dropna(subset=["segment"])
        stores = data.drop_duplicates(subset=["store_id"])
        total_stores = len(stores)
        store_counts = stores.groupby("segment")["store_id"].nunique()

        total_amount = float(data["amount"].sum()) if "amount" in data.columns else 0.0
        amount_sums = data.groupby("segment")["amount"].sum() if "amount" in data.columns else pd.Series(dtype=float)

        rows = []
        for seg, count in store_counts.items():
            amt = float(amount_sums.get(seg, 0.0))
            rows.append(
                {
                    "segment": seg,
                    "store_count": int(count),
                    "store_count_proportion": count / total_stores if total_stores else 0.0,
                    "amount_sum": amt,
                    "amount_contribution_proportion": amt / total_amount if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns).sort_values("store_count", ascending=False).reset_index(drop=True)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def build_table(self, df=None):
        src = self.filtered if df is None else df
        headers = list(self.COLUMN_LABELS.values())
        if src is None or src.empty:
            return pd.DataFrame(columns=headers)

        t = src.sort_values(["biz_id", "trans_date"], kind="mergesort")
        table = pd.DataFrame(
            {
                "Business Group": t["biz_id"].values,
                "Transaction Date": pd.to_datetime(t["trans_date"]).dt.strftime("%Y-%m-%d").values,
                "Store ID": t["store_id"].values,
                "Brand": t["brand_name"].values,
                "Org Path": t["org_path"].values,
                "Private Domain Type": t["private_domain_type"].values,
                "RFM Segment": t["segment"].values,
                "Avg Monthly Amount": pd.to_numeric(t["monetary"], errors="coerce").round(2).values,
                "Value Tag": t["value_tag"].values,
                "Data Detail Link": t["detail_link"].values,
            }
        )
        return table

    def render(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "(no records)"
        return table.to_string(index=False)

    def _describe_filters(self):
        parts = []
        if self.segment_filter is not None:
            parts.append(f"segment={self.segment_filter}")
        if self.date_filter is not None:
            parts.append(
                f"dates={self.date_filter[0].strftime('%Y-%m-%d')}..{self.date_filter[1].strftime('%Y-%m-%d')}"
            )
        return ", ".join(parts) if parts else "none"

    def _print_table(self, output_func):
        output_func(f"Active filters: {self._describe_filters()}  |  rows: {len(self.filtered)}")
        output_func(self.render())

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def run_interactive(self, input_func=input, output_func=print):
        if self.data is None:
            output_func("No data loaded.")
            return

        output_func(self.HELP_TEXT)
        self._print_table(output_func)

        while True:
            try:
                raw = input_func("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                output_func("\nExiting.")
                break

            if raw is None:
                break
            line = raw.strip()
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()
            args = parts[1:]

            if cmd in ("quit", "exit", "q"):
                output_func("Exiting.")
                break
            elif cmd == "help":
                output_func(self.HELP_TEXT)
            elif cmd == "show":
                self._print_table(output_func)
            elif cmd == "segments":
                stats = self.segment_statistics()
                if stats.empty:
                    output_func("No segment statistics available.")
                else:
                    output_func(stats.to_string(index=False))
            elif cmd == "segment":
                if not args:
                    output_func("Usage: segment <name>. Available: " + ", ".join(self.available_segments()))
                    continue
                name = " ".join(args)
                if self.filter_by_segment(name):
                    self._print_table(output_func)
                else:
                    output_func(f"Unknown segment '{name}'. Available: " + ", ".join(self.available_segments()))
            elif cmd == "dates":
                if len(args) != 2:
                    output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                if self.filter_by_date_range(args[0], args[1]):
                    self._print_table(output_func)
                else:
                    output_func("Invalid date range. Use YYYY-MM-DD with start <= end.")
            elif cmd == "reset":
                self.reset_filters()
                self._print_table(output_func)
            else:
                output_func(f"Unknown command '{cmd}'. Type 'help' for the command list.")
