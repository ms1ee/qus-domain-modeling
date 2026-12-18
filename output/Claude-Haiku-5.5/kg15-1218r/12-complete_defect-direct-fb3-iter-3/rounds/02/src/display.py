"""Command-line display and interactive query of processed results."""

import pandas as pd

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
    "detail_link",
]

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

TABLE_HEADERS = {
    "biz_id": "biz_id",
    "trans_date": "trans_date",
    "store_id": "store_id",
    "brand_name": "brand",
    "org_path": "org_path",
    "private_domain_type": "private_domain_type",
    "segment": "rfm_segment",
    "monetary": "avg_monthly_amount",
    "value_tag": "value_tag",
    "detail_link": "Data Detail Link",
}

MENU_TEXT = (
    "Options:\n"
    "  1) Show all records (clear filters)\n"
    "  2) Filter by segment type\n"
    "  3) Filter by transaction date range\n"
    "  4) Clear filters\n"
    "  5) Show segment statistics\n"
    "  q) Quit"
)


class DataDisplay:
    """Tabular display and interactive filtering of processed store data."""

    def __init__(self):
        self._data = pd.DataFrame(columns=REQUIRED_COLUMNS)

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        if df is None:
            raise ValueError("df must not be None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Missing columns for display: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        self._data = data.reset_index(drop=True)

    def get_data(self):
        return self._data.copy()

    def get_segment_names(self):
        if self._data.empty:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    # ------------------------------------------------------------------ #
    # Filtering
    # ------------------------------------------------------------------ #
    def query(self, segment=None, start=None, end=None):
        """Return records matching the optional segment and date range."""
        data = self._data
        if segment:
            data = data[data["segment"].str.lower() == str(segment).strip().lower()]
        if start is not None:
            data = data[data["trans_date"] >= pd.Timestamp(start)]
        if end is not None:
            end_exclusive = pd.Timestamp(end) + pd.Timedelta(days=1)
            data = data[data["trans_date"] < end_exclusive]
        return data.copy()

    def filter_by_segment(self, segment):
        """Records whose RFM segment type equals `segment` (case-insensitive)."""
        return self.query(segment=segment)

    def filter_by_date_range(self, start, end):
        """Records with trans_date in [start, end] (inclusive days)."""
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date.")
        return self.query(start=start_ts, end=end_ts)

    # ------------------------------------------------------------------ #
    # Statistics and rendering
    # ------------------------------------------------------------------ #
    def segment_statistics(self):
        """Store count and transaction amount contribution per segment."""
        columns = [
            "segment",
            "store_count",
            "store_ratio",
            "amount_total",
            "amount_ratio",
        ]
        data = self._data.dropna(subset=["segment"])
        if data.empty:
            return pd.DataFrame(columns=columns)

        total_stores = data["store_id"].nunique()
        total_amount = data["amount"].sum() if "amount" in data.columns else 0.0

        grouped = data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum") if "amount" in data.columns
            else ("store_id", "size"),
        )
        grouped = grouped.reset_index()
        grouped["store_ratio"] = grouped["store_count"] / max(total_stores, 1)
        if total_amount:
            grouped["amount_ratio"] = grouped["amount_total"] / total_amount
        else:
            grouped["amount_ratio"] = 0.0
        return grouped[columns].sort_values("store_count", ascending=False).reset_index(
            drop=True
        )

    def build_table(self, df):
        """Select, order and format the display columns."""
        if df is None or df.empty:
            return pd.DataFrame(columns=[TABLE_HEADERS[c] for c in TABLE_COLUMNS])
        table = df[TABLE_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime(
            "%Y-%m-%d"
        )
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        table = table.rename(columns=TABLE_HEADERS)
        return table.reset_index(drop=True)

    def render_table(self, df):
        """Return the printable table text for the given records."""
        if df is None or df.empty:
            return "No records match the current filters."
        table = self.build_table(df)
        return table.to_string(index=False)

    # ------------------------------------------------------------------ #
    # Interactive query
    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        """Interactive loop: filter by segment or date range, table updates live."""
        segment = None
        start = None
        end = None
        segments = self.get_segment_names()

        output_func("Available segment types: " + (", ".join(segments) or "None"))

        while True:
            try:
                current = self.query(segment=segment, start=start, end=end)
            except Exception as exc:  # defensive: keep the loop alive
                output_func(f"Error while filtering: {exc}")
                current = self._data.iloc[0:0]

            output_func(
                "\nActive filters: segment={}, start={}, end={}".format(
                    segment or "All",
                    start.strftime("%Y-%m-%d") if start is not None else "-",
                    end.strftime("%Y-%m-%d") if end is not None else "-",
                )
            )
            output_func(f"Matching records: {len(current)}")
            output_func(self.render_table(current))
            output_func("\n" + MENU_TEXT)

            try:
                choice = str(input_func("Select option: ")).strip().lower()
            except (EOFError, KeyboardInterrupt):
                output_func("\nExiting.")
                break

            if choice == "1":
                segment, start, end = None, None, None
            elif choice == "2":
                try:
                    name = str(input_func("Segment type name: ")).strip()
                except (EOFError, KeyboardInterrupt):
                    output_func("\nExiting.")
                    break
                matched = [s for s in segments if s.lower() == name.lower()]
                if matched:
                    segment = matched[0]
                else:
                    output_func(f"Unknown segment type: '{name}'.")
            elif choice == "3":
                try:
                    start_text = str(
                        input_func("Start date (YYYY-MM-DD, blank = no lower bound): ")
                    ).strip()
                    end_text = str(
                        input_func("End date (YYYY-MM-DD, blank = no upper bound): ")
                    ).strip()
                except (EOFError, KeyboardInterrupt):
                    output_func("\nExiting.")
                    break
                try:
                    new_start = pd.to_datetime(start_text) if start_text else None
                    new_end = pd.to_datetime(end_text) if end_text else None
                    if new_start is not None and new_end is not None and new_start > new_end:
                        raise ValueError("start date is later than end date")
                    start, end = new_start, new_end
                except (ValueError, TypeError) as exc:
                    output_func(f"Invalid date range: {exc}")
            elif choice == "4":
                segment, start, end = None, None, None
            elif choice == "5":
                output_func(self.segment_statistics().to_string(index=False))
            elif choice in ("q", "quit", "exit"):
                output_func("Exiting.")
                break
            else:
                output_func("Invalid option, please try again.")
