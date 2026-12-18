"""Command-line tabular display and interactive query for processed store data."""

import pandas as pd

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

# (source column, display label) in table order.
DISPLAY_FIELDS = [
    ("biz_id", "Biz ID"),
    ("trans_date", "Trans Date"),
    ("store_id", "Store ID"),
    ("brand_name", "Brand"),
    ("org_path", "Org Path"),
    ("private_domain_type", "Private Domain"),
    ("segment", "RFM Segment"),
    ("monetary", "Avg Monthly Amount"),
    ("value_tag", "Value Tag"),
    ("detail_link", "Data Detail Link"),
]

HELP_TEXT = (
    "Commands:\n"
    "  show                         - show the current filtered table\n"
    "  segment <name>|all           - filter by RFM segment (e.g. segment High-Value Customer)\n"
    "  dates <start> <end>|all      - filter by transaction date range (YYYY-MM-DD)\n"
    "  stats                        - segment store-count and amount-contribution statistics\n"
    "  clear                        - remove all filters\n"
    "  help                         - show this help\n"
    "  quit                         - exit"
)


class DataDisplay:
    """Holds processed data, applies filters and renders tables."""

    def __init__(self):
        self.data = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.clear_filters()

    def clear_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def _require_data(self):
        if self.data is None:
            raise RuntimeError("call load_processed_data() first")

    def get_filtered_data(self):
        """Return raw rows matching the current segment and date filters."""
        self._require_data()
        df = self.data
        if self.segment_filter is not None:
            df = df[df["segment"] == self.segment_filter]
        if self.start_date is not None:
            df = df[df["trans_date"] >= self.start_date]
        if self.end_date is not None:
            df = df[df["trans_date"] <= self.end_date]
        return df.reset_index(drop=True)

    def filter_by_segment(self, segment):
        self._require_data()
        self.segment_filter = segment
        return self.get_filtered_data()

    def filter_by_date_range(self, start=None, end=None):
        self._require_data()
        self.start_date = pd.to_datetime(start).normalize() if start else None
        self.end_date = pd.to_datetime(end).normalize() if end else None
        if self.start_date is not None and self.end_date is not None and self.start_date > self.end_date:
            raise ValueError("start date is after end date")
        return self.get_filtered_data()

    def format_table(self, df):
        view = df.copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = view["monetary"].astype(float).round(2)
        view = view[[c for c, _ in DISPLAY_FIELDS]].rename(columns=dict(DISPLAY_FIELDS))
        return view

    def render_table(self, df=None):
        if df is None:
            df = self.get_filtered_data()
        if df.empty:
            return "No matching records."
        return self.format_table(df).to_string(index=False, max_colwidth=80)

    def segment_statistics(self):
        """Store-count and transaction-amount contribution proportion per segment."""
        self._require_data()
        df = self.data
        total_stores = df["store_id"].nunique()
        total_amount = float(df["amount"].sum())
        rows = []
        for segment in SEGMENT_NAMES:
            seg_df = df[df["segment"] == segment]
            store_count = int(seg_df["store_id"].nunique())
            amount = float(seg_df["amount"].sum())
            rows.append(
                {
                    "segment": segment,
                    "store_count": store_count,
                    "store_ratio": round(store_count / total_stores, 4) if total_stores else 0.0,
                    "total_amount": round(amount, 2),
                    "amount_ratio": round(amount / total_amount, 4) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows)

    @staticmethod
    def _match_segment(text):
        lowered = text.strip().lower()
        for name in SEGMENT_NAMES:
            if name.lower() == lowered:
                return name
        return None

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop with real-time filtered table updates."""
        self._require_data()
        out = output_func
        out("Retail Brand High-Value Store Operations Analytics")
        out(HELP_TEXT)
        out(self.render_table())

        while True:
            try:
                line = input_func("query> ")
            except EOFError:
                break

            parts = line.strip().split(maxsplit=1)
            if not parts:
                continue
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                out(HELP_TEXT)
            elif cmd == "show":
                out(self.render_table())
            elif cmd == "segment":
                if not arg or arg.lower() == "all":
                    self.segment_filter = None
                else:
                    name = self._match_segment(arg)
                    if name is None:
                        out(f"Unknown segment '{arg}'. Valid: {', '.join(SEGMENT_NAMES)}")
                        continue
                    self.segment_filter = name
                out(self.render_table())
            elif cmd == "dates":
                if not arg or arg.lower() == "all":
                    self.start_date = None
                    self.end_date = None
                    out(self.render_table())
                    continue
                tokens = arg.split()
                if len(tokens) != 2:
                    out("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates all")
                    continue
                try:
                    self.filter_by_date_range(tokens[0], tokens[1])
                except (ValueError, TypeError) as exc:
                    out(f"Invalid date range: {exc}")
                    continue
                out(self.render_table())
            elif cmd == "stats":
                out(self.segment_statistics().to_string(index=False))
            elif cmd == "clear":
                self.clear_filters()
                out(self.render_table())
            else:
                out(f"Unknown command '{cmd}'. Type 'help' for the command list.")
        out("Bye.")
