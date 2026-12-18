"""Command-line display and interactive query of processed store data."""

import pandas as pd


class DataDisplay:
    """Shows processed RFM / value-tag results as a table and supports filtering."""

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
        self._df = pd.DataFrame()
        self._current = pd.DataFrame()

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("df must not be None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._df = data
        self._current = data

    # ------------------------------------------------------------------ #
    # Table formatting
    # ------------------------------------------------------------------ #
    def _display_frame(self, df):
        cols = [c for c in self.COLUMN_LABELS if c in df.columns]
        out = df[cols].copy()
        if "trans_date" in out.columns:
            out["trans_date"] = out["trans_date"].dt.strftime("%Y-%m-%d")
        if "monetary" in out.columns:
            out["monetary"] = out["monetary"].map(
                lambda v: f"{float(v):,.2f}" if pd.notna(v) else "-"
            )
        labels = {c: self.COLUMN_LABELS[c] for c in cols}
        return out.rename(columns=labels)

    def format_table(self, df=None):
        target = self._current if df is None else df
        if target is None or target.empty:
            return "No records to display."
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in target.columns]
        ordered = target.sort_values(by=sort_cols, kind="mergesort") if sort_cols else target
        return self._display_frame(ordered).to_string(index=False)

    def show(self, df=None):
        print(self.format_table(df))

    # ------------------------------------------------------------------ #
    # Filtering
    # ------------------------------------------------------------------ #
    def list_segments(self):
        if self._df.empty or "segment" not in self._df.columns:
            return []
        return sorted(self._df["segment"].dropna().unique().tolist())

    def filter_by_segment(self, segment):
        if self._df.empty:
            self._current = self._df
            return self._current
        mask = self._df["segment"].astype(str).str.strip().str.casefold() == str(segment).strip().casefold()
        self._current = self._df[mask]
        return self._current

    def filter_by_date_range(self, start=None, end=None):
        if self._df.empty:
            self._current = self._df
            return self._current
        mask = pd.Series(True, index=self._df.index)
        if start:
            start_ts = pd.to_datetime(start, errors="coerce")
            if pd.isna(start_ts):
                raise ValueError(f"Invalid start date: {start}")
            mask &= self._df["trans_date"] >= start_ts
        if end:
            end_ts = pd.to_datetime(end, errors="coerce")
            if pd.isna(end_ts):
                raise ValueError(f"Invalid end date: {end}")
            mask &= self._df["trans_date"] <= end_ts
        self._current = self._df[mask]
        return self._current

    def reset_filter(self):
        self._current = self._df
        return self._current

    # ------------------------------------------------------------------ #
    # Segment statistics
    # ------------------------------------------------------------------ #
    def segment_statistics(self, df=None):
        """Store count and transaction amount contribution per segment type."""
        columns = ["segment", "store_count", "store_ratio", "total_amount", "amount_ratio"]
        target = self._df if df is None else df
        if target is None or target.empty or "segment" not in target.columns:
            return pd.DataFrame(columns=columns)

        total_stores = target["store_id"].nunique()
        total_amount = float(pd.to_numeric(target["amount"], errors="coerce").sum())
        grouped = target.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            total_amount=("amount", "sum"),
        )
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = (
            grouped["total_amount"] / total_amount if total_amount > 0 else 0.0
        )
        return grouped.reset_index()[columns]

    # ------------------------------------------------------------------ #
    # Interactive query
    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        menu = (
            "\nOptions:\n"
            "  1 - Show all records\n"
            "  2 - Filter by RFM segment type\n"
            "  3 - Filter by date range (YYYY-MM-DD)\n"
            "  4 - Segment statistics\n"
            "  5 - Reset filter\n"
            "  q - Quit"
        )
        output_func("Available segment types: " + ", ".join(self.list_segments()))
        output_func(self.format_table(self._current))

        while True:
            output_func(menu)
            try:
                choice = str(input_func("Select option: ")).strip().lower()
            except EOFError:
                break

            if choice in ("q", "quit", "exit"):
                break
            elif choice == "1":
                self.reset_filter()
                output_func(self.format_table(self._current))
            elif choice == "2":
                try:
                    seg = str(input_func("Segment type: ")).strip()
                except EOFError:
                    break
                filtered = self.filter_by_segment(seg)
                output_func(self.format_table(filtered))
            elif choice == "3":
                try:
                    raw = str(input_func("Date range 'start end' (blank allowed): ")).strip()
                except EOFError:
                    break
                parts = raw.split()
                start = parts[0] if len(parts) > 0 else None
                end = parts[1] if len(parts) > 1 else None
                try:
                    filtered = self.filter_by_date_range(start, end)
                    output_func(self.format_table(filtered))
                except ValueError as exc:
                    output_func(f"Error: {exc}")
            elif choice == "4":
                stats = self.segment_statistics(self._current)
                if stats.empty:
                    output_func("No records to summarize.")
                else:
                    output_func(stats.to_string(index=False))
            elif choice == "5":
                self.reset_filter()
                output_func(self.format_table(self._current))
            else:
                output_func("Unknown option, please try again.")
