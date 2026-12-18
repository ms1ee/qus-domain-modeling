"""Command-line display, drill-down link presentation and interactive filtering."""

import pandas as pd

SEGMENT_TYPES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General New Customer",
    "General Development Customer",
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

MENU_TEXT = """
========== Store Operations Analytics ==========
1) Show current table
2) Filter by segment type
3) Filter by date range (YYYY-MM-DD)
4) Show segment statistics
5) Clear all filters
0) Exit
================================================"""


class DataDisplay:
    """Presents processed high-value store data and supports interactive queries."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("No processed data provided.")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
            data = data.sort_values(sort_cols, kind="mergesort")
        self._data = data.reset_index(drop=True)
        self._segment = None
        self._start = None
        self._end = None

    # ----- filtering -----
    def filter_by_segment(self, df, segment):
        if not segment or "segment" not in df.columns:
            return df
        return df[df["segment"] == segment]

    def filter_by_date_range(self, df, start=None, end=None):
        if "trans_date" not in df.columns:
            return df
        dates = pd.to_datetime(df["trans_date"])
        mask = pd.Series(True, index=df.index)
        if start is not None:
            mask &= dates >= pd.Timestamp(start)
        if end is not None:
            mask &= dates <= pd.Timestamp(end)
        return df[mask]

    def set_segment_filter(self, segment):
        self._segment = segment

    def set_date_range(self, start=None, end=None):
        self._start = pd.Timestamp(start) if start is not None else None
        self._end = pd.Timestamp(end) if end is not None else None

    def clear_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    def filtered_data(self):
        df = self.filter_by_segment(self._data, self._segment)
        df = self.filter_by_date_range(df, self._start, self._end)
        return df

    # ----- rendering -----
    def render_table(self, df=None):
        if df is None:
            df = self.filtered_data()
        if df.empty:
            return "No records match the current filters."
        cols = [c for c in DISPLAY_COLUMNS if c in df.columns]
        view = df[cols].copy()
        if "trans_date" in view.columns:
            view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        if "monetary" in view.columns:
            view["monetary"] = view["monetary"].astype(float).round(2)
        view = view.rename(columns={"monetary": "avg_monthly_amount"})
        with pd.option_context(
            "display.max_columns", None,
            "display.width", 250,
            "display.max_colwidth", None,
        ):
            return view.to_string(index=False)

    def _status_line(self):
        seg = self._segment if self._segment else "ALL"
        start = self._start.strftime("%Y-%m-%d") if self._start is not None else "-"
        end = self._end.strftime("%Y-%m-%d") if self._end is not None else "-"
        return f"Filters -> segment: {seg} | date: {start} to {end} | rows: {len(self.filtered_data())}"

    def show(self):
        print(self._status_line())
        print(self.render_table(self.filtered_data()))

    def segment_statistics(self, df=None):
        """Store count proportion and amount contribution proportion per segment."""
        data = self._data if df is None else df
        cols = [
            "segment_type",
            "store_count",
            "store_count_proportion",
            "total_amount",
            "amount_contribution_proportion",
        ]
        if data.empty or "segment" not in data.columns:
            return pd.DataFrame(columns=cols)

        total_stores = data["store_id"].nunique()
        total_amount = float(pd.to_numeric(data["amount"]).sum())
        rows = []
        for seg, g in data.groupby("segment"):
            store_count = g["store_id"].nunique()
            amount = float(pd.to_numeric(g["amount"]).sum())
            rows.append(
                {
                    "segment_type": seg,
                    "store_count": int(store_count),
                    "store_count_proportion": round(store_count / total_stores, 4) if total_stores else 0.0,
                    "total_amount": round(amount, 2),
                    "amount_contribution_proportion": round(amount / total_amount, 4) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=cols).sort_values("segment_type").reset_index(drop=True)

    # ----- interaction -----
    def _choose_segment(self, input_func):
        print("Segment types:")
        for i, name in enumerate(SEGMENT_TYPES, start=1):
            print(f"  {i}. {name}")
        raw = input_func("Enter segment number or name (blank = all): ").strip()
        if not raw:
            return None
        if raw.isdigit():
            idx = int(raw)
            if 1 <= idx <= len(SEGMENT_TYPES):
                return SEGMENT_TYPES[idx - 1]
            raise ValueError("Segment number out of range.")
        if raw in SEGMENT_TYPES:
            return raw
        if "segment" in self._data.columns and raw in set(self._data["segment"]):
            return raw
        raise ValueError(f"Unknown segment type: {raw}")

    @staticmethod
    def _parse_date(text):
        text = text.strip()
        if not text:
            return None
        return pd.to_datetime(text, format="%Y-%m-%d")

    def run_interactive(self, input_func=input):
        if self._data.empty:
            print("No processed data to display.")
            return
        self.show()
        while True:
            print(MENU_TEXT)
            try:
                choice = input_func("Select an option: ").strip()
            except EOFError:
                print()
                break
            try:
                if choice == "0":
                    break
                elif choice == "1":
                    self.show()
                elif choice == "2":
                    self._segment = self._choose_segment(input_func)
                    self.show()
                elif choice == "3":
                    start = self._parse_date(input_func("Start date (YYYY-MM-DD, blank = none): "))
                    end = self._parse_date(input_func("End date (YYYY-MM-DD, blank = none): "))
                    self.set_date_range(start, end)
                    self.show()
                elif choice == "4":
                    print(self.segment_statistics().to_string(index=False))
                elif choice == "5":
                    self.clear_filters()
                    self.show()
                else:
                    print("Invalid option. Please try again.")
            except ValueError as exc:
                print(f"Input error: {exc}")
            except EOFError:
                print()
                break
