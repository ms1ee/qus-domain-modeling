"""Command-line tabular display and interactive query of processed store data."""

import pandas as pd

from data_processor import SEGMENT_TYPES

REQUIRED_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link", "amount",
]

HELP_TEXT = (
    "Commands:\n"
    "  segment <name>|all          filter by RFM segment type (e.g. segment High-Value Customer)\n"
    "  dates <YYYY-MM-DD> <YYYY-MM-DD>|all   filter by transaction date range\n"
    "  stats                       show segment store/amount proportions\n"
    "  show                        re-render the current filtered table\n"
    "  help                        show this help\n"
    "  quit                        exit"
)


class DataDisplay:
    """Renders processed data as tables and supports interactive filtering."""

    def __init__(self):
        self.processed_df = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        if not isinstance(df, pd.DataFrame):
            raise TypeError("processed data must be a pandas DataFrame")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.processed_df = data.sort_values(
            ["biz_id", "trans_date"], kind="mergesort"
        ).reset_index(drop=True)
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def _require_data(self):
        if self.processed_df is None:
            raise ValueError("No processed data loaded. Call load_processed_data first.")
        return self.processed_df

    def get_segment_types(self):
        return list(SEGMENT_TYPES)

    def _canonical_segment(self, name):
        for seg in SEGMENT_TYPES:
            if seg.lower() == str(name).strip().lower():
                return seg
        raise ValueError(f"Unknown segment '{name}'. Valid types: {', '.join(SEGMENT_TYPES)}")

    def filter_data(self, segment=None, start_date=None, end_date=None):
        """Return rows matching the optional segment and inclusive date range."""
        data = self._require_data().copy()
        if segment is not None and str(segment).strip().lower() not in ("", "all"):
            seg = self._canonical_segment(segment)
            data = data[data["segment"] == seg]
        if start_date is not None and str(start_date).strip() != "":
            start = pd.to_datetime(start_date)
            data = data[data["trans_date"] >= start]
        if end_date is not None and str(end_date).strip() != "":
            end = pd.to_datetime(end_date)
            data = data[data["trans_date"] <= end]
        return data.reset_index(drop=True)

    def build_table(self, df):
        """Build the display table with the required columns."""
        df = df.reset_index(drop=True)
        return pd.DataFrame({
            "Business Group": df["biz_id"],
            "Transaction Date": df["trans_date"].dt.strftime("%Y-%m-%d"),
            "Store ID": df["store_id"],
            "Brand": df["brand_name"],
            "Org Path": df["org_path"],
            "Private Domain Type": df["private_domain_type"],
            "RFM Segment": df["segment"],
            "Avg Monthly Amount": df["monetary"].astype(float).round(2),
            "Value Tag": df["value_tag"],
            "Data Detail Link": df["detail_link"],
        })

    def render_table(self, df):
        """Return a text rendering of the table for the given rows."""
        if df is None or df.empty:
            return "No matching records."
        return self.build_table(df).to_string(index=False)

    def segment_statistics(self, df=None):
        """Store count and amount contribution proportions for each segment type."""
        data = self._require_data() if df is None else df
        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum()) if "amount" in data.columns else 0.0

        rows = []
        for seg in SEGMENT_TYPES:
            seg_rows = data[data["segment"] == seg]
            store_count = int(seg_rows["store_id"].nunique())
            amount = float(seg_rows["amount"].sum()) if not seg_rows.empty else 0.0
            rows.append({
                "segment": seg,
                "store_count": store_count,
                "store_ratio": store_count / total_stores if total_stores else 0.0,
                "amount_total": round(amount, 2),
                "amount_ratio": amount / total_amount if total_amount else 0.0,
            })
        return pd.DataFrame(rows)

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop; each command re-renders the filtered table."""
        self._require_data()
        output_func(HELP_TEXT)
        self._show(output_func)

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
            if verb == "help":
                output_func(HELP_TEXT)
                continue
            if verb == "stats":
                output_func(self.segment_statistics().to_string(index=False))
                continue
            if verb == "show":
                self._show(output_func)
                continue
            if verb == "segment":
                new_segment = None if arg.lower() in ("", "all") else arg
                try:
                    self.filter_data(new_segment, self.start_date, self.end_date)
                    self.segment_filter = new_segment
                except ValueError as exc:
                    output_func(f"Error: {exc}")
                    continue
                self._show(output_func)
                continue
            if verb == "dates":
                pieces = arg.split()
                if not pieces or arg.lower() == "all":
                    new_start, new_end = None, None
                elif len(pieces) == 2:
                    new_start, new_end = pieces[0], pieces[1]
                else:
                    output_func("Error: usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>|all")
                    continue
                try:
                    self.filter_data(self.segment_filter, new_start, new_end)
                    self.start_date, self.end_date = new_start, new_end
                except ValueError as exc:
                    output_func(f"Error: invalid date range ({exc})")
                    continue
                self._show(output_func)
                continue

            output_func(f"Unknown command '{verb}'. Type 'help' for the command list.")

        output_func("Goodbye.")

    def _show(self, output_func):
        filtered = self.filter_data(self.segment_filter, self.start_date, self.end_date)
        output_func(f"Rows: {len(filtered)} | segment={self.segment_filter or 'all'} "
                    f"| dates={self.start_date or '*'} to {self.end_date or '*'}")
        output_func(self.render_table(filtered))
