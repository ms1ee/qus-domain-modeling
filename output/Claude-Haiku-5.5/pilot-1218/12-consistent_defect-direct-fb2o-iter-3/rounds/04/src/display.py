"""Command-line display, filtering and interaction for processed store data."""

import pandas as pd

DISPLAY_HEADERS = {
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
TABLE_ORDER = list(DISPLAY_HEADERS.keys())


class DataDisplay:
    """Holds processed transaction-level data and renders filtered tables."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        if df is None:
            self._data = pd.DataFrame()
            return
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self._data = data
        self._segment = None
        self._start = None
        self._end = None

    def get_data(self):
        return self._data

    # ------------------------------------------------------------------ #
    def filter_by_segment(self, segment, df=None):
        data = self._data if df is None else df
        if data.empty or not segment:
            return data.copy()
        mask = data["segment"].astype(str).str.lower() == str(segment).strip().lower()
        return data[mask].copy()

    def filter_by_date_range(self, start=None, end=None, df=None):
        data = self._data if df is None else df
        if data.empty:
            return data.copy()
        result = data
        if start is not None:
            result = result[result["trans_date"] >= pd.Timestamp(start)]
        if end is not None:
            result = result[result["trans_date"] <= pd.Timestamp(end)]
        return result.copy()

    def segment_statistics(self, df=None):
        data = self._data if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if data.empty:
            return pd.DataFrame(columns=columns)

        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        rows = []
        for seg, g in data.groupby("segment"):
            store_count = int(g["store_id"].nunique())
            amount_total = float(g["amount"].sum())
            rows.append({
                "segment": seg,
                "store_count": store_count,
                "store_ratio": round(store_count / total_stores, 4) if total_stores else 0.0,
                "amount_total": round(amount_total, 2),
                "amount_ratio": round(amount_total / total_amount, 4) if total_amount else 0.0,
            })
        return pd.DataFrame(rows, columns=columns).sort_values(
            "store_count", ascending=False).reset_index(drop=True)

    # ------------------------------------------------------------------ #
    def build_table(self, df=None):
        data = self._data if df is None else df
        headers = list(DISPLAY_HEADERS.values())
        if data.empty:
            return pd.DataFrame(columns=headers)

        table = data.sort_values(["biz_id", "trans_date"], kind="mergesort").copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table = table[TABLE_ORDER].rename(columns=DISPLAY_HEADERS)
        return table.reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "(no matching records)"
        with pd.option_context("display.max_colwidth", None,
                               "display.width", 250,
                               "display.max_columns", None):
            return table.to_string(index=False)

    def render_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "(no statistics available)"
        with pd.option_context("display.width", 200, "display.max_columns", None):
            return stats.to_string(index=False)

    # ------------------------------------------------------------------ #
    def current_view(self):
        view = self.filter_by_segment(self._segment)
        view = self.filter_by_date_range(self._start, self._end, df=view)
        return view

    def print_table(self, df=None, output_func=print):
        output_func(self.render_table(df))

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop with segment / date-range filters."""
        menu = (
            "\n=== Interactive Query ===\n"
            "1. Filter by segment type (current: {seg})\n"
            "2. Filter by date range (current: {rng})\n"
            "3. Clear all filters\n"
            "4. Show segment statistics\n"
            "5. Show table\n"
            "q. Quit"
        )
        self._print_view(output_func)
        while True:
            seg_label = self._segment or "All"
            rng_label = f"{self._fmt(self._start)} ~ {self._fmt(self._end)}" \
                if (self._start or self._end) else "All"
            output_func(menu.format(seg=seg_label, rng=rng_label))
            try:
                choice = str(input_func("Select an option: ")).strip().lower()
            except (EOFError, KeyboardInterrupt):
                output_func("\nExiting.")
                break

            if choice in ("q", "quit", "exit"):
                output_func("Bye.")
                break
            elif choice == "1":
                segs = sorted(self._data["segment"].dropna().unique()) if not self._data.empty else []
                output_func("Available segments: " + ", ".join(segs))
                value = str(input_func("Segment name (blank = all): ")).strip()
                if value and value not in segs:
                    matched = [s for s in segs if s.lower() == value.lower()]
                    if not matched:
                        output_func(f"Unknown segment: {value}")
                        continue
                    value = matched[0]
                self._segment = value or None
                self._print_view(output_func)
            elif choice == "2":
                start = self._parse_date(input_func("Start date YYYY-MM-DD (blank = none): "), output_func)
                end = self._parse_date(input_func("End date YYYY-MM-DD (blank = none): "), output_func)
                if start is False or end is False:
                    continue
                self._start, self._end = start, end
                self._print_view(output_func)
            elif choice == "3":
                self._segment = None
                self._start = None
                self._end = None
                self._print_view(output_func)
            elif choice == "4":
                output_func(self.render_statistics(self.current_view()))
            elif choice == "5":
                self._print_view(output_func)
            else:
                output_func("Invalid option, please try again.")

    # ------------------------------------------------------------------ #
    def _print_view(self, output_func):
        view = self.current_view()
        output_func(f"Matching records: {len(view)}")
        output_func(self.render_table(view))

    @staticmethod
    def _fmt(ts):
        return ts.strftime("%Y-%m-%d") if ts is not None else "-"

    @staticmethod
    def _parse_date(text, output_func):
        text = str(text).strip()
        if not text:
            return None
        try:
            return pd.Timestamp(text)
        except (ValueError, TypeError):
            output_func(f"Invalid date: {text}")
            return False
