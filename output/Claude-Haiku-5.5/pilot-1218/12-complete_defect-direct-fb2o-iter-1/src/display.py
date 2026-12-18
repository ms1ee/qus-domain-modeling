"""Command-line table display and interactive query for processed store data."""

from datetime import timedelta

import pandas as pd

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
    "biz_id": "Biz ID",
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


class DataDisplay:
    """Displays processed data in tabular form and supports interactive filtering."""

    def __init__(self):
        self.data = None
        self.filtered = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date"]) if "biz_id" in data.columns \
                else data.sort_values("trans_date")
        self.data = data.reset_index(drop=True)
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        self.filtered = self.data
        return self.filtered

    # ------------------------------------------------------------- filtering
    def _apply_filters(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded.")
        df = self.data
        if self.segment_filter is not None:
            df = df[df["segment"] == self.segment_filter]
        if self.start_date is not None:
            df = df[df["trans_date"] >= self.start_date]
        if self.end_date is not None:
            df = df[df["trans_date"] < self.end_date + timedelta(days=1)]
        self.filtered = df
        return df

    def filter_by_segment(self, segment):
        """Filter by RFM segment name (case-insensitive). None or '' clears the filter."""
        if self.data is None:
            raise RuntimeError("No processed data loaded.")
        if segment is None or str(segment).strip() == "":
            self.segment_filter = None
        else:
            available = [s for s in self.data["segment"].dropna().unique()]
            matches = [s for s in available if s.lower() == str(segment).strip().lower()]
            if not matches:
                raise ValueError(
                    f"Unknown segment '{segment}'. Available: " + ", ".join(sorted(available))
                )
            self.segment_filter = matches[0]
        return self._apply_filters()

    def filter_by_date_range(self, start=None, end=None):
        """Filter by inclusive transaction date range (YYYY-MM-DD). None clears a bound."""
        if self.data is None:
            raise RuntimeError("No processed data loaded.")
        start_ts = pd.to_datetime(start) if start not in (None, "") else None
        end_ts = pd.to_datetime(end) if end not in (None, "") else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self.start_date = start_ts
        self.end_date = end_ts
        return self._apply_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        self.filtered = self.data
        return self.filtered

    # ------------------------------------------------------------- rendering
    def get_table(self, df=None):
        src = self.filtered if df is None else df
        if src is None or src.empty:
            return pd.DataFrame(columns=[HEADERS[c] for c in DISPLAY_COLUMNS])
        table = src.sort_values(["biz_id", "trans_date"])[DISPLAY_COLUMNS].copy() \
            if "biz_id" in src.columns else src[DISPLAY_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        return table.rename(columns=HEADERS)

    def render(self, df=None):
        table = self.get_table(df)
        if table.empty:
            return "No matching records."
        return table.to_string(index=False)

    def segment_statistics(self, df=None):
        """Store-count proportion and transaction-amount contribution per segment."""
        src = self.data if df is None else df
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        if src is None or src.empty:
            return pd.DataFrame(columns=columns)

        stores = src.drop_duplicates(subset=["store_id"])
        store_counts = stores.groupby("segment")["store_id"].nunique()
        amount_totals = src.groupby("segment")["amount"].sum()

        total_stores = store_counts.sum()
        total_amount = amount_totals.sum()

        stats = pd.DataFrame(
            {
                "segment": store_counts.index,
                "store_count": store_counts.to_numpy(),
                "store_ratio": (store_counts / total_stores).round(4).to_numpy(),
                "amount_total": amount_totals.reindex(store_counts.index).round(2).to_numpy(),
                "amount_ratio": (
                    amount_totals.reindex(store_counts.index) / total_amount
                ).round(4).to_numpy(),
            }
        )
        return stats[columns]

    def help_text(self):
        return (
            "Commands:\n"
            "  segment <name>         filter by RFM segment (e.g. segment High-Value Customer)\n"
            "  segment all            clear segment filter\n"
            "  date <start> <end>     filter by date range YYYY-MM-DD YYYY-MM-DD\n"
            "  date all               clear date filter\n"
            "  stats                  show segment statistics\n"
            "  show                   show current filtered table\n"
            "  reset                  clear all filters\n"
            "  help                   show this help\n"
            "  quit                   exit"
        )

    # ------------------------------------------------------------ interaction
    def interactive(self, input_func=input, output_func=print):
        if self.data is None:
            raise RuntimeError("No processed data loaded.")
        output_func(self.help_text())
        output_func(self.render())
        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if not line:
                continue
            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "segment":
                    if arg.lower() == "all" or arg == "":
                        self.filter_by_segment(None)
                    else:
                        self.filter_by_segment(arg)
                    output_func(self.render())
                elif cmd == "date":
                    parts = arg.split()
                    if len(parts) == 1 and parts[0].lower() == "all":
                        self.filter_by_date_range(None, None)
                    elif len(parts) == 2:
                        self.filter_by_date_range(parts[0], parts[1])
                    else:
                        output_func("Usage: date <start YYYY-MM-DD> <end YYYY-MM-DD> | date all")
                        continue
                    output_func(self.render())
                elif cmd == "stats":
                    output_func(self.segment_statistics(self.filtered).to_string(index=False))
                elif cmd == "show":
                    output_func(self.render())
                elif cmd == "reset":
                    self.reset_filters()
                    output_func(self.render())
                elif cmd == "help":
                    output_func(self.help_text())
                else:
                    output_func(f"Unknown command: {cmd}. Type 'help' for usage.")
            except ValueError as exc:
                output_func(f"Error: {exc}")
