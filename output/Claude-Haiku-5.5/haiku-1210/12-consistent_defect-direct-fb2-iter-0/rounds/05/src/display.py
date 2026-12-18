"""Command-line tabular display and interactive query of processed store data."""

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
    "amount",
    "value_tag",
    "detail_link",
]

DISPLAY_COLUMNS = [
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

DISPLAY_HEADERS = {
    "biz_id": "Business Group",
    "trans_date": "Transaction Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Structure",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

STATS_COLUMNS = ["segment", "store_count", "store_ratio_pct", "amount_total", "amount_ratio_pct"]

MENU_TEXT = (
    "\n=== High-Value Store Operations Analytics ===\n"
    "  1. Show all records\n"
    "  2. Filter by RFM segment type\n"
    "  3. Filter by transaction date range\n"
    "  4. Segment statistics (store and amount proportions)\n"
    "  r. Reset filters\n"
    "  q. Quit"
)


class DataDisplay:
    """Presents processed data as tables and supports interactive filtering."""

    def __init__(self):
        self._data = None
        self._segment = None
        self._start = None
        self._end = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("Processed data is None.")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self.reset_filters()

    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    # ------------------------------------------------------------------
    # Filtering
    # ------------------------------------------------------------------
    def available_segments(self):
        if self._data is None or self._data.empty:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        """Set the segment filter (None or empty clears it) and return the current view."""
        if self._data is None:
            raise RuntimeError("No processed data loaded.")
        if segment is None or str(segment).strip() == "":
            self._segment = None
        else:
            wanted = str(segment).strip().lower()
            matches = [s for s in self.available_segments() if s.lower() == wanted]
            if not matches:
                raise ValueError(f"Unknown segment type: {segment}")
            self._segment = matches[0]
        return self.current_view()

    def filter_by_date_range(self, start=None, end=None):
        """Set the transaction date range (inclusive) and return the current view."""
        if self._data is None:
            raise RuntimeError("No processed data loaded.")
        self._start = pd.to_datetime(start) if start else None
        self._end = pd.to_datetime(end) if end else None
        if self._start is not None and self._end is not None and self._start > self._end:
            raise ValueError("Start date is after end date.")
        return self.current_view()

    def current_view(self):
        if self._data is None:
            return pd.DataFrame(columns=REQUIRED_COLUMNS)
        view = self._data
        if self._segment is not None:
            view = view[view["segment"] == self._segment]
        if self._start is not None:
            view = view[view["trans_date"] >= self._start]
        if self._end is not None:
            view = view[view["trans_date"] <= self._end]
        return view.reset_index(drop=True)

    # ------------------------------------------------------------------
    # Formatting
    # ------------------------------------------------------------------
    def build_table(self, df):
        table = df[DISPLAY_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        return table.rename(columns=DISPLAY_HEADERS)

    @staticmethod
    def render(df):
        if df is None or df.empty:
            return "No records to display."
        return df.to_string(index=False)

    def segment_statistics(self, df=None):
        source = self._data if df is None else df
        if source is None or source.empty:
            return pd.DataFrame(columns=STATS_COLUMNS)

        stores = source[["store_id", "segment"]].drop_duplicates()
        store_count = stores.groupby("segment").size().rename("store_count")
        amount_total = source.groupby("segment")["amount"].sum().rename("amount_total")
        stats = pd.concat([store_count, amount_total], axis=1).fillna(0).reset_index()
        stats = stats.rename(columns={"index": "segment"})

        total_stores = stats["store_count"].sum()
        total_amount = stats["amount_total"].sum()
        stats["store_ratio_pct"] = (
            stats["store_count"] / total_stores * 100 if total_stores > 0 else 0.0
        ).round(2)
        stats["amount_ratio_pct"] = (
            stats["amount_total"] / total_amount * 100 if total_amount > 0 else 0.0
        ).round(2)
        stats = stats.sort_values("store_count", ascending=False).reset_index(drop=True)
        return stats[STATS_COLUMNS]

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def run_interactive(self, input_func=input, output_func=print):
        if self._data is None:
            raise RuntimeError("No processed data loaded.")

        try:
            while True:
                output_func(MENU_TEXT)
                choice = input_func("Enter choice: ").strip().lower()

                if choice in ("q", "quit", "exit"):
                    break

                if choice in ("1", "r"):
                    self.reset_filters()
                elif choice == "2":
                    names = self.available_segments()
                    for idx, name in enumerate(names, start=1):
                        output_func(f"  {idx}. {name}")
                    answer = input_func("Segment (name or number, blank = clear): ").strip()
                    try:
                        if answer.isdigit():
                            segment = names[int(answer) - 1]
                        else:
                            segment = answer
                        self.filter_by_segment(segment)
                    except (ValueError, IndexError) as exc:
                        output_func(f"Invalid input: {exc}")
                        continue
                elif choice == "3":
                    start = input_func("Start date (YYYY-MM-DD, blank = none): ").strip()
                    end = input_func("End date (YYYY-MM-DD, blank = none): ").strip()
                    try:
                        self.filter_by_date_range(start or None, end or None)
                    except (ValueError, TypeError) as exc:
                        output_func(f"Invalid input: {exc}")
                        continue
                elif choice == "4":
                    output_func(self.render(self.segment_statistics()))
                    continue
                else:
                    output_func("Unknown option.")
                    continue

                view = self.current_view()
                output_func(
                    f"Filter: segment={self._segment or 'ALL'}, "
                    f"start={self._start.date() if self._start is not None else 'ANY'}, "
                    f"end={self._end.date() if self._end is not None else 'ANY'}"
                )
                output_func(f"Matched {len(view)} row(s)")
                output_func(self.render(self.build_table(view)))
        except EOFError:
            pass
