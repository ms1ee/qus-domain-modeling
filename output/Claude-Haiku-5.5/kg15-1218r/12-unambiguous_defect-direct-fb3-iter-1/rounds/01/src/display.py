"""Command-line tabular display, drill-down links and interactive querying."""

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
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
]

TABLE_COLUMNS = REQUIRED_COLUMNS
TABLE_HEADERS = [
    "Biz ID", "Transaction Date", "Store ID", "Brand", "Org Path",
    "Private Domain Type", "RFM Segment", "Avg Monthly Amount", "Value Tag",
    "Data Detail Link",
]

HELP_TEXT = """Commands:
  show                      redisplay the current table
  segment <name>            filter by RFM segment type (e.g. segment High-Value Customer)
  dates <start> <end>       filter by transaction date range, format YYYY-MM-DD
  clear                     remove all filters
  stats                     show segment store-count and amount proportions
  help                      show this help
  quit                      exit"""


class DataDisplay:
    """Presents processed store data as a table with interactive filtering."""

    def __init__(self):
        self.data = None
        self.current = None
        self.segment_filter = None
        self.date_range = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("No processed data provided")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Missing required columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        data = data.sort_values(["biz_id", "trans_date"], kind="mergesort")
        self.data = data.reset_index(drop=True)
        self.segment_filter = None
        self.date_range = None
        self.current = self.data.copy()

    def _require_data(self):
        if self.data is None:
            raise ValueError("No processed data loaded")

    def clear_filters(self):
        self._require_data()
        self.segment_filter = None
        self.date_range = None
        return self._apply_filters()

    def filter_by_segment(self, segment):
        self._require_data()
        lookup = {s.lower(): s for s in SEGMENT_NAMES}
        key = str(segment).strip().lower()
        if key not in lookup:
            raise ValueError(
                f"Unknown segment '{segment}'. Valid: {', '.join(SEGMENT_NAMES)}"
            )
        self.segment_filter = lookup[key]
        return self._apply_filters()

    def filter_by_date_range(self, start, end):
        self._require_data()
        try:
            start_ts = pd.to_datetime(str(start), format="%Y-%m-%d")
            end_ts = pd.to_datetime(str(end), format="%Y-%m-%d")
        except (ValueError, TypeError) as exc:
            raise ValueError("Dates must use the format YYYY-MM-DD") from exc
        if start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        self.date_range = (start_ts, end_ts)
        return self._apply_filters()

    def _apply_filters(self):
        result = self.data
        if self.segment_filter is not None:
            result = result[result["segment"] == self.segment_filter]
        if self.date_range is not None:
            start_ts, end_ts = self.date_range
            result = result[(result["trans_date"] >= start_ts) & (result["trans_date"] <= end_ts)]
        self.current = result.reset_index(drop=True)
        return self.current.copy()

    def build_table(self, df=None):
        target = self.current if df is None else df
        if target is None or target.empty:
            return "No records match the current filters."
        view = target[TABLE_COLUMNS].copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        view["monetary"] = pd.to_numeric(view["monetary"], errors="coerce").round(2)
        view.columns = TABLE_HEADERS
        return view.to_string(index=False)

    def show(self, df=None):
        self._require_data()
        filters = []
        if self.segment_filter:
            filters.append(f"segment={self.segment_filter}")
        if self.date_range:
            filters.append(
                f"dates={self.date_range[0]:%Y-%m-%d}..{self.date_range[1]:%Y-%m-%d}"
            )
        header = "Filters: " + (", ".join(filters) if filters else "none")
        target = self.current if df is None else df
        count = 0 if target is None else len(target)
        print(header)
        print(f"Rows: {count}")
        print(self.build_table(df))

    def build_segment_summary(self):
        self._require_data()
        data = self.data
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum()) if "amount" in data.columns else 0.0
        rows = []
        for seg in SEGMENT_NAMES:
            sub = data[data["segment"] == seg]
            stores = sub["store_id"].nunique()
            amount = float(sub["amount"].sum()) if "amount" in sub.columns else 0.0
            rows.append({
                "segment": seg,
                "store_count": stores,
                "store_ratio": round(stores / total_stores, 4) if total_stores else 0.0,
                "amount_total": round(amount, 2),
                "amount_ratio": round(amount / total_amount, 4) if total_amount else 0.0,
            })
        return pd.DataFrame(rows, columns=columns).to_string(index=False)

    def run_interactive(self, input_func=input):
        self._require_data()
        print(HELP_TEXT)
        self.show()
        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = str(raw).strip()
            if not line:
                continue
            parts = line.split(maxsplit=1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    print(HELP_TEXT)
                elif cmd == "show":
                    self.show()
                elif cmd == "segment":
                    if not arg:
                        raise ValueError("Usage: segment <segment name>")
                    self.filter_by_segment(arg)
                    self.show()
                elif cmd == "dates":
                    tokens = arg.split()
                    if len(tokens) != 2:
                        raise ValueError("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    self.filter_by_date_range(tokens[0], tokens[1])
                    self.show()
                elif cmd == "clear":
                    self.clear_filters()
                    self.show()
                elif cmd == "stats":
                    print(self.build_segment_summary())
                else:
                    print(f"Unknown command '{cmd}'. Type 'help' for the command list.")
            except ValueError as exc:
                print(f"Error: {exc}")
