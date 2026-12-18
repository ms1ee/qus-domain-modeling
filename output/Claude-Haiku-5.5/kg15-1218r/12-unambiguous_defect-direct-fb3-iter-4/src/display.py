"""Command-line display, drill-down links and interactive filtering."""

import pandas as pd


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

RENAME_MAP = {
    "biz_id": "Business Group",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Structure",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

SEGMENT_NAMES = [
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
    """Presents processed store analytics in tabular form with interactive filters."""

    def __init__(self):
        self.data = pd.DataFrame()

    def load_processed_data(self, df):
        self.data = df.copy() if df is not None else pd.DataFrame()

    # ------------------------------------------------------------------
    # Table building
    # ------------------------------------------------------------------
    def build_table(self, df=None):
        source = self.data if df is None else df
        if source is None or source.empty:
            return pd.DataFrame(columns=[RENAME_MAP[c] for c in TABLE_COLUMNS])

        table = source.copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table = table.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        table = table[TABLE_COLUMNS].rename(columns=RENAME_MAP)
        table["Avg Monthly Amount"] = table["Avg Monthly Amount"].round(2)
        return table.reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def show(self, df=None):
        print(self.render_table(df))

    # ------------------------------------------------------------------
    # Filters and statistics
    # ------------------------------------------------------------------
    def filter_by_segment(self, segment, df=None):
        source = self.data if df is None else df
        if source is None or source.empty or not segment:
            return source.copy() if source is not None else pd.DataFrame()
        mask = source["segment"].astype(str).str.strip().str.lower() == segment.strip().lower()
        return source[mask].copy()

    def filter_by_date_range(self, start=None, end=None, df=None):
        source = self.data if df is None else df
        if source is None or source.empty:
            return pd.DataFrame()
        dates = pd.to_datetime(source["trans_date"])
        mask = pd.Series(True, index=source.index)
        if start:
            mask &= dates >= pd.to_datetime(start)
        if end:
            mask &= dates <= pd.to_datetime(end)
        return source[mask].copy()

    def segment_statistics(self, df=None):
        """Store count proportion and transaction amount contribution per segment."""
        source = self.data if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if source is None or source.empty:
            return pd.DataFrame(columns=columns)

        total_stores = source["store_id"].nunique()
        total_amount = source["amount"].sum()
        rows = []
        for segment, group in source.groupby("segment"):
            store_count = group["store_id"].nunique()
            amount_total = group["amount"].sum()
            rows.append(
                {
                    "segment": segment,
                    "store_count": store_count,
                    "store_ratio": store_count / total_stores if total_stores else 0.0,
                    "amount_total": round(float(amount_total), 2),
                    "amount_ratio": amount_total / total_amount if total_amount else 0.0,
                }
            )
        stats = pd.DataFrame(rows, columns=columns)
        stats["store_ratio"] = (stats["store_ratio"] * 100).round(2).astype(str) + "%"
        stats["amount_ratio"] = (stats["amount_ratio"] * 100).round(2).astype(str) + "%"
        return stats.sort_values("store_count", ascending=False).reset_index(drop=True)

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def run_interactive(self, input_func=input, output_func=print):
        segment = None
        start = None
        end = None

        help_text = (
            "Commands:\n"
            "  s  filter by RFM segment (name or number)\n"
            "  d  filter by date range (YYYY-MM-DD YYYY-MM-DD)\n"
            "  t  show segment statistics\n"
            "  r  reset filters\n"
            "  q  quit"
        )

        while True:
            filtered = self.filter_by_segment(segment, self.data)
            filtered = self.filter_by_date_range(start, end, filtered)
            output_func(
                f"\nFilters -> segment: {segment or 'ALL'} | "
                f"date: {start or '*'} to {end or '*'} | rows: {len(filtered)}"
            )
            output_func(self.render_table(filtered))

            command = str(input_func("\n[s/d/t/r/q/h] > ")).strip().lower()

            if command == "q":
                break
            elif command == "r":
                segment, start, end = None, None, None
            elif command == "s":
                output_func("Segments:")
                for idx, name in enumerate(SEGMENT_NAMES, start=1):
                    output_func(f"  {idx}. {name}")
                choice = str(input_func("Enter segment name or number (blank = all): ")).strip()
                if not choice:
                    segment = None
                elif choice.isdigit() and 1 <= int(choice) <= len(SEGMENT_NAMES):
                    segment = SEGMENT_NAMES[int(choice) - 1]
                else:
                    segment = choice
            elif command == "d":
                raw = str(input_func("Enter start and end date (YYYY-MM-DD, blank = open): ")).split()
                try:
                    start = raw[0] if len(raw) >= 1 else None
                    end = raw[1] if len(raw) >= 2 else None
                    if start:
                        pd.to_datetime(start)
                    if end:
                        pd.to_datetime(end)
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    start, end = None, None
            elif command == "t":
                output_func(self.segment_statistics(self.data).to_string(index=False))
            elif command == "h":
                output_func(help_text)
            else:
                output_func("Unknown command.\n" + help_text)
