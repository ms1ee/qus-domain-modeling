"""Command-line display and interactive querying of processed results."""

import pandas as pd


class DataDisplay:
    REQUIRED_COLUMNS = [
        "biz_id", "trans_date", "store_id", "brand_name", "org_path",
        "private_domain_type", "amount", "monetary", "segment", "value_tag",
        "detail_link",
    ]

    SEGMENT_ORDER = [
        "High-Value Customer",
        "Important Retention Customer",
        "Important Development Customer",
        "Important Recovery Customer",
        "General Value Customer",
        "General Retained Customer",
        "General New Customer",
        "General Development Customer",
    ]

    HELP_TEXT = (
        "Commands:\n"
        "  show                         show the current filtered table\n"
        "  segments                     list available segment types\n"
        "  segment <name>               filter by segment type (case-insensitive)\n"
        "  segment all                  clear the segment filter\n"
        "  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter by transaction date range\n"
        "  dates all                    clear the date filter\n"
        "  stats                        segment store-count and amount proportions\n"
        "  reset                        clear all filters\n"
        "  help                         show this help\n"
        "  quit                         exit\n"
    )

    def __init__(self):
        self._data = None
        self._segment_filter = None
        self._date_range = None

    # ------------------------------------------------------------------
    def load_processed_data(self, df: pd.DataFrame):
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data
        self._segment_filter = None
        self._date_range = None

    def _require_data(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    # ------------------------------------------------------------------
    def filter_by_segment(self, segment: str, df: pd.DataFrame = None) -> pd.DataFrame:
        self._require_data()
        base = self._data if df is None else df
        target = str(segment).strip().lower()
        mask = base["segment"].astype(str).str.strip().str.lower() == target
        return base[mask]

    def filter_by_date_range(self, start, end, df: pd.DataFrame = None) -> pd.DataFrame:
        self._require_data()
        base = self._data if df is None else df
        start_ts = pd.Timestamp(start)
        end_ts = pd.Timestamp(end)
        mask = (base["trans_date"] >= start_ts) & (base["trans_date"] <= end_ts)
        return base[mask]

    def current_view(self) -> pd.DataFrame:
        self._require_data()
        view = self._data
        if self._segment_filter is not None:
            view = self.filter_by_segment(self._segment_filter, view)
        if self._date_range is not None:
            view = self.filter_by_date_range(self._date_range[0], self._date_range[1], view)
        return view

    def segment_statistics(self, df: pd.DataFrame = None) -> pd.DataFrame:
        self._require_data()
        base = self._data if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount_sum", "amount_ratio"]
        if base.empty:
            return pd.DataFrame(columns=columns)

        total_stores = base["store_id"].nunique()
        total_amount = float(base["amount"].sum())

        grouped = base.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_sum=("amount", "sum"),
        ).reset_index()
        grouped["store_ratio"] = grouped["store_count"] / total_stores if total_stores else 0.0
        grouped["amount_ratio"] = grouped["amount_sum"] / total_amount if total_amount else 0.0

        order = {name: i for i, name in enumerate(self.SEGMENT_ORDER)}
        grouped["_order"] = grouped["segment"].map(lambda s: order.get(s, len(order)))
        grouped = grouped.sort_values(["_order", "segment"]).drop(columns="_order")
        grouped["store_ratio"] = grouped["store_ratio"].map(lambda x: f"{x:.2%}")
        grouped["amount_ratio"] = grouped["amount_ratio"].map(lambda x: f"{x:.2%}")
        return grouped[columns].reset_index(drop=True)

    def build_table(self, df: pd.DataFrame = None) -> pd.DataFrame:
        self._require_data()
        base = self._data if df is None else df
        table = base.sort_values(["biz_id", "trans_date"], kind="mergesort").copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table = table.rename(columns={
            "monetary": "avg_monthly_amount",
            "segment": "rfm_segment",
        })
        columns = [
            "biz_id", "trans_date", "store_id", "brand_name", "org_path",
            "private_domain_type", "rfm_segment", "avg_monthly_amount",
            "value_tag", "detail_link",
        ]
        table["avg_monthly_amount"] = table["avg_monthly_amount"].round(2)
        return table[columns].reset_index(drop=True)

    def render_table(self, df: pd.DataFrame = None) -> str:
        table = self.build_table(df)
        if table.empty:
            return "(no matching records)"
        return table.to_string(index=False)

    # ------------------------------------------------------------------
    def run_interactive(self, input_func=input, output_func=print):
        self._require_data()
        output_func("High-value store operations analytics. Type 'help' for commands.")
        output_func(self.render_table())

        while True:
            try:
                line = input_func("> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if line is None:
                break
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(self.HELP_TEXT)
            elif cmd == "show":
                output_func(self.render_table(self.current_view()))
            elif cmd == "segments":
                for name in self.SEGMENT_ORDER:
                    output_func(f"  {name}")
            elif cmd == "segment":
                name = line[len("segment"):].strip()
                if not name:
                    output_func("Usage: segment <name>")
                    continue
                if name.lower() == "all":
                    self._segment_filter = None
                    output_func("Segment filter cleared.")
                else:
                    known = {s.lower(): s for s in self.SEGMENT_ORDER}
                    if name.lower() in known:
                        self._segment_filter = known[name.lower()]
                    else:
                        self._segment_filter = name
                    output_func(f"Segment filter set to: {self._segment_filter}")
                output_func(self.render_table(self.current_view()))
            elif cmd == "dates":
                if len(parts) == 2 and parts[1].lower() == "all":
                    self._date_range = None
                    output_func("Date filter cleared.")
                elif len(parts) == 3:
                    start = pd.to_datetime(parts[1], format="%Y-%m-%d", errors="coerce")
                    end = pd.to_datetime(parts[2], format="%Y-%m-%d", errors="coerce")
                    if pd.isna(start) or pd.isna(end):
                        output_func("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    if start > end:
                        output_func("Start date must not be after end date.")
                        continue
                    self._date_range = (start, end)
                    output_func(f"Date filter set to: {start:%Y-%m-%d} .. {end:%Y-%m-%d}")
                else:
                    output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD> | dates all")
                    continue
                output_func(self.render_table(self.current_view()))
            elif cmd == "stats":
                output_func(self.segment_statistics(self.current_view()).to_string(index=False))
            elif cmd == "reset":
                self._segment_filter = None
                self._date_range = None
                output_func("All filters cleared.")
                output_func(self.render_table())
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
