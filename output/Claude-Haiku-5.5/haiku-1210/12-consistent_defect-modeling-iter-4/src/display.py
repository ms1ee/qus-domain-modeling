"""Command-line result display and interactive query."""

import pandas as pd

from data_processor import compute_segment_statistics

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

DISPLAY_COLUMNS = [
    ("biz_id", "Business Group"),
    ("trans_date", "Trans Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Structure"),
    ("private_domain_type", "Private Domain Type"),
    ("segment", "RFM Segment"),
    ("monetary", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("detail_link", "Data Detail Link"),
]


class DataDisplay:
    """Displays processed store analytics as tables and supports interactive queries."""

    def __init__(self):
        self._data = pd.DataFrame(columns=REQUIRED_COLUMNS)

    def load_processed_data(self, df):
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data.sort_values(
            ["biz_id", "trans_date"], kind="mergesort"
        ).reset_index(drop=True)

    # -- filtering ------------------------------------------------------------

    @staticmethod
    def filter_by_segment(df, segment):
        if not segment:
            return df
        return df[df["segment"] == segment].reset_index(drop=True)

    @staticmethod
    def filter_by_date_range(df, start=None, end=None):
        mask = pd.Series(True, index=df.index)
        if start is not None:
            mask &= df["trans_date"] >= pd.Timestamp(start)
        if end is not None:
            mask &= df["trans_date"] <= pd.Timestamp(end)
        return df[mask].reset_index(drop=True)

    def segment_names(self):
        if self._data.empty:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    # -- rendering --------------------------------------------------------------

    def build_table(self, df=None):
        data = self._data if df is None else df
        if data.empty:
            return pd.DataFrame(columns=[label for _, label in DISPLAY_COLUMNS])
        table = data.sort_values(["biz_id", "trans_date"], kind="mergesort").copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        table = table[[col for col, _ in DISPLAY_COLUMNS]]
        table.columns = [label for _, label in DISPLAY_COLUMNS]
        return table.reset_index(drop=True)

    def render(self, df=None):
        data = self._data if df is None else df
        if data.empty:
            return "No matching records."
        return self.build_table(data).to_string(index=False)

    def render_segment_statistics(self, df=None):
        data = self._data if df is None else df
        stats = compute_segment_statistics(data)
        if stats.empty:
            return "No segment statistics available."
        view = stats.copy()
        view["store_count_proportion"] = (view["store_count_proportion"] * 100).round(2).astype(str) + "%"
        view["amount_contribution_proportion"] = (
            view["amount_contribution_proportion"] * 100
        ).round(2).astype(str) + "%"
        view["amount"] = view["amount"].round(2)
        view.columns = [
            "Segment",
            "Store Count",
            "Store Proportion",
            "Total Amount",
            "Amount Contribution",
        ]
        return view.to_string(index=False)

    def show(self, df=None):
        print(self.render(df))

    # -- interactive query ------------------------------------------------------

    def apply_filters(self, segment=None, start=None, end=None):
        result = self.filter_by_segment(self._data, segment)
        result = self.filter_by_date_range(result, start, end)
        return result

    def run_interactive(self, input_func=input, output_func=print):
        segment = None
        start = None
        end = None
        menu = (
            "\nOptions:\n"
            "  1) Show all records (reset filters)\n"
            "  2) Filter by segment type\n"
            "  3) Filter by date range (YYYY-MM-DD)\n"
            "  4) Show segment statistics\n"
            "  0) Quit"
        )
        while True:
            filtered = self.apply_filters(segment, start, end)
            status = (
                f"Filters -> segment: {segment or 'ALL'}, "
                f"start: {start.strftime('%Y-%m-%d') if start is not None else 'ANY'}, "
                f"end: {end.strftime('%Y-%m-%d') if end is not None else 'ANY'}, "
                f"rows: {len(filtered)}"
            )
            output_func(status)
            output_func(self.render(filtered))
            output_func(menu)
            try:
                choice = str(input_func("Select option: ")).strip()
            except EOFError:
                break

            if choice == "0":
                break
            elif choice == "1":
                segment, start, end = None, None, None
            elif choice == "2":
                names = self.segment_names()
                output_func("Available segments:")
                for idx, name in enumerate(names, start=1):
                    output_func(f"  {idx}) {name}")
                try:
                    raw = str(input_func("Segment name (or number): ")).strip()
                except EOFError:
                    break
                if raw.isdigit() and 1 <= int(raw) <= len(names):
                    segment = names[int(raw) - 1]
                elif raw in names:
                    segment = raw
                else:
                    output_func(f"Unknown segment: '{raw}'")
            elif choice == "3":
                try:
                    raw_start = str(input_func("Start date (blank for none): ")).strip()
                    raw_end = str(input_func("End date (blank for none): ")).strip()
                except EOFError:
                    break
                try:
                    new_start = pd.to_datetime(raw_start, format="%Y-%m-%d") if raw_start else None
                    new_end = pd.to_datetime(raw_end, format="%Y-%m-%d") if raw_end else None
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                if new_start is not None and new_end is not None and new_start > new_end:
                    output_func("Start date is after end date.")
                    continue
                start, end = new_start, new_end
            elif choice == "4":
                output_func(self.render_segment_statistics(self._data))
            else:
                output_func("Invalid option.")
