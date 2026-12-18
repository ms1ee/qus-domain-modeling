"""Command-line tabular display and interactive query of processed results."""
import pandas as pd


class DataDisplay:
    """Presents processed store analytics as tables and supports interactive filtering."""

    REQUIRED_COLUMNS = [
        "biz_id",
        "trans_date",
        "store_id",
        "brand_name",
        "org_path",
        "private_domain_type",
        "segment",
        "monetary",
        "value_tag",
        "git_repo",
        "detail_link",
        "amount",
    ]

    HELP_TEXT = (
        "Commands:\n"
        "  all                          show all records\n"
        "  segments                     show segment statistics and list segment types\n"
        "  segment <segment name>       filter by RFM segment type (e.g. High-Value Customer)\n"
        "  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range\n"
        "  reset                        clear filters and show all records\n"
        "  help                         show this help\n"
        "  quit                         exit"
    )

    def __init__(self):
        self.processed_df = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("Processed data must not be None")
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self.processed_df = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort").reset_index(
            drop=True
        )

    def _require_loaded(self):
        if self.processed_df is None:
            raise ValueError("No processed data loaded. Call load_processed_data() first.")

    def build_table(self, df=None):
        """Build the display table with the required columns."""
        data = self.processed_df if df is None else df
        if data is None:
            raise ValueError("No processed data loaded.")
        dates = pd.to_datetime(data["trans_date"]).dt.strftime("%Y-%m-%d")
        store_ids = data["store_id"].astype(str)
        repos = data["git_repo"].astype(str)
        table = pd.DataFrame(
            {
                "Business Group": data["biz_id"].astype(str).to_numpy(),
                "Trans Date": dates.to_numpy(),
                "Store ID": store_ids.to_numpy(),
                "Brand": data["brand_name"].astype(str).to_numpy(),
                "Org Path": data["org_path"].astype(str).to_numpy(),
                "Private Domain": data["private_domain_type"].astype(str).to_numpy(),
                "RFM Segment": data["segment"].astype(str).to_numpy(),
                "Avg Monthly Amount": pd.to_numeric(data["monetary"], errors="coerce").round(2).to_numpy(),
                "Value Tag": data["value_tag"].astype(str).to_numpy(),
                "Repo Link": ("repo://" + repos + "/" + store_ids + "?date=" + dates).to_numpy(),
                "Data Detail Link": data["detail_link"].astype(str).to_numpy(),
            }
        )
        return table

    def filter_by_segment(self, segment):
        self._require_loaded()
        target = str(segment).strip().lower()
        mask = self.processed_df["segment"].astype(str).str.strip().str.lower() == target
        return self.processed_df[mask].reset_index(drop=True)

    def filter_by_date_range(self, start, end):
        self._require_loaded()
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        dates = self.processed_df["trans_date"]
        mask = (dates >= start_ts) & (dates <= end_ts)
        return self.processed_df[mask].reset_index(drop=True)

    def available_segments(self):
        self._require_loaded()
        return sorted(self.processed_df["segment"].dropna().astype(str).unique().tolist())

    def segment_statistics(self):
        """Store count and transaction amount contribution proportions per segment."""
        self._require_loaded()
        data = self.processed_df
        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        stats = data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        )
        stats["store_ratio_pct"] = (stats["store_count"] / total_stores * 100.0) if total_stores else 0.0
        stats["amount_ratio_pct"] = (stats["amount_total"] / total_amount * 100.0) if total_amount else 0.0
        stats = stats.round({"store_ratio_pct": 2, "amount_ratio_pct": 2, "amount_total": 2}).reset_index()
        return stats.sort_values("store_count", ascending=False).reset_index(drop=True)

    def show(self, df=None, output_func=print):
        table = self.build_table(df)
        output_func(f"Rows: {len(table)}")
        if table.empty:
            output_func("No matching records.")
            return
        with pd.option_context("display.max_columns", None, "display.width", 300, "display.max_colwidth", None):
            output_func(table.to_string(index=False))

    def run_interactive(self, input_func=input, output_func=print):
        """Run the interactive query loop."""
        self._require_loaded()
        output_func(self.HELP_TEXT)
        self.show(output_func=output_func)

        while True:
            try:
                line = input_func("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            line = (line or "").strip()
            if not line:
                continue
            parts = line.split(maxsplit=1)
            command = parts[0].lower()
            argument = parts[1].strip() if len(parts) > 1 else ""

            try:
                if command in ("quit", "exit", "q"):
                    break
                elif command == "help":
                    output_func(self.HELP_TEXT)
                elif command in ("all", "reset", "show"):
                    self.show(output_func=output_func)
                elif command == "segments":
                    stats = self.segment_statistics()
                    with pd.option_context("display.width", 300, "display.max_columns", None):
                        output_func(stats.to_string(index=False))
                    output_func("Segment types: " + ", ".join(self.available_segments()))
                elif command == "segment":
                    if not argument:
                        output_func("Usage: segment <segment name>")
                        continue
                    result = self.filter_by_segment(argument)
                    if result.empty:
                        output_func(f"No records for segment '{argument}'. Available: {', '.join(self.available_segments())}")
                    else:
                        self.show(result, output_func=output_func)
                elif command == "dates":
                    tokens = argument.split()
                    if len(tokens) != 2:
                        output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                        continue
                    result = self.filter_by_date_range(tokens[0], tokens[1])
                    self.show(result, output_func=output_func)
                else:
                    output_func(f"Unknown command: {command}. Type 'help' for options.")
            except (ValueError, TypeError) as exc:
                output_func(f"Error: {exc}")
