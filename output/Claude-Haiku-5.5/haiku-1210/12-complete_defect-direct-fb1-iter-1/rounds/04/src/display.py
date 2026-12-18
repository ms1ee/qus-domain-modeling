"""Command-line display and interactive querying of processed results."""
import pandas as pd


class DataDisplay:
    """Presents processed store transactions as tables with interactive filters."""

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

    HEADERS = {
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

    MENU = (
        "Commands:\n"
        "  1 / all      - show all records (clear filters)\n"
        "  2 / segment  - filter by RFM segment type\n"
        "  3 / date     - filter by transaction date range\n"
        "  4 / stats    - segment store-count and amount proportions\n"
        "  h            - show this help\n"
        "  q            - quit"
    )

    def __init__(self):
        self.data = pd.DataFrame()
        self.filter_segment = None
        self.filter_start = None
        self.filter_end = None

    # ------------------------------------------------------------------ #
    # Data loading and filtering
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        if df is None:
            self.data = pd.DataFrame()
            self.clear_filters()
            return
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
        if sort_cols:
            data = data.sort_values(sort_cols, kind="mergesort")
        self.data = data.reset_index(drop=True)
        self.clear_filters()

    def segment_names(self):
        if self.data.empty or "segment" not in self.data.columns:
            return []
        return sorted(self.data["segment"].dropna().unique().tolist())

    def clear_filters(self):
        self.filter_segment = None
        self.filter_start = None
        self.filter_end = None

    def filter_by_segment(self, segment):
        self.filter_segment = segment if segment else None
        return self.get_filtered_data()

    def filter_by_date_range(self, start=None, end=None):
        start_ts = self._to_timestamp(start)
        end_ts = self._to_timestamp(end)
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date is later than end date")
        self.filter_start = start_ts
        self.filter_end = end_ts
        return self.get_filtered_data()

    @staticmethod
    def _to_timestamp(value):
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return None
            return pd.to_datetime(value, format="%Y-%m-%d")
        return pd.Timestamp(value)

    def get_filtered_data(self):
        df = self.data
        if df.empty:
            return df
        if self.filter_segment and "segment" in df.columns:
            df = df[df["segment"].astype(str).str.lower() == self.filter_segment.lower()]
        if self.filter_start is not None and "trans_date" in df.columns:
            df = df[df["trans_date"] >= self.filter_start]
        if self.filter_end is not None and "trans_date" in df.columns:
            df = df[df["trans_date"] <= self.filter_end]
        return df

    def _resolve_segment(self, choice, names):
        choice = choice.strip()
        if not choice:
            return None
        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(names):
                return names[idx]
            return None
        for name in names:
            if name.lower() == choice.lower():
                return name
        return None

    # ------------------------------------------------------------------ #
    # Rendering
    # ------------------------------------------------------------------ #
    def format_table(self, df=None):
        if df is None:
            df = self.get_filtered_data()
        if df is None or df.empty:
            return "No records match the current filter."

        view = df.reindex(columns=self.DISPLAY_COLUMNS).copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"], errors="coerce").dt.strftime("%Y-%m-%d")
        view["monetary"] = pd.to_numeric(view["monetary"], errors="coerce").round(2)
        view = view.rename(columns=self.HEADERS)

        header = f"Rows: {len(view)}"
        with pd.option_context(
            "display.max_columns", None,
            "display.width", 300,
            "display.max_colwidth", None,
        ):
            return header + "\n" + view.to_string(index=False)

    def show_segment_statistics(self):
        df = self.data
        if df.empty or "segment" not in df.columns or "store_id" not in df.columns:
            return "No data available."
        stores = df.drop_duplicates(subset=["store_id"])
        counts = stores.groupby("segment").size()
        amounts = df.groupby("segment")["amount"].sum()
        stat = pd.DataFrame({"Stores": counts, "Amount": amounts}).fillna(0)
        total_stores = stat["Stores"].sum()
        total_amount = stat["Amount"].sum()
        stat["Store %"] = (stat["Stores"] / total_stores * 100) if total_stores > 0 else 0.0
        stat["Amount %"] = (stat["Amount"] / total_amount * 100) if total_amount > 0 else 0.0
        stat = stat.round(2)
        stat.index.name = "RFM Segment"
        return stat.to_string()

    # ------------------------------------------------------------------ #
    # Interactive loop
    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        if self.data.empty:
            output_func("No processed data to display.")
            return

        output_func(self.MENU)
        output_func(self.format_table())
        try:
            while True:
                raw = input_func("\nquery> ")
                cmd = raw.strip().lower()

                if cmd in ("q", "quit", "exit"):
                    break
                if cmd in ("h", "help", "?"):
                    output_func(self.MENU)
                elif cmd in ("1", "all", "reset"):
                    self.clear_filters()
                    output_func(self.format_table())
                elif cmd in ("2", "segment"):
                    names = self.segment_names()
                    output_func("Segment types:")
                    for i, name in enumerate(names, 1):
                        output_func(f"  {i}. {name}")
                    choice = input_func("Enter segment name or number: ")
                    seg = self._resolve_segment(choice, names)
                    if seg is None:
                        output_func("Unknown segment.")
                        continue
                    self.filter_by_segment(seg)
                    output_func(self.format_table())
                elif cmd in ("3", "date"):
                    start = input_func("Start date (YYYY-MM-DD, blank for none): ")
                    end = input_func("End date (YYYY-MM-DD, blank for none): ")
                    try:
                        self.filter_by_date_range(start, end)
                    except ValueError as exc:
                        output_func(f"Invalid date range: {exc}")
                        continue
                    output_func(self.format_table())
                elif cmd in ("4", "stats"):
                    output_func(self.show_segment_statistics())
                elif cmd == "":
                    continue
                else:
                    output_func("Unknown command. Type 'h' for help.")
        except EOFError:
            pass
