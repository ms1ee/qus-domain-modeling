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
    "value_tag",
    "detail_link",
    "amount",
]

TABLE_HEADERS = {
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

HELP_TEXT = """Commands:
  segment <name>            filter by RFM segment (e.g. segment High-Value Customer)
  dates <start> <end>       filter by trans_date range, format YYYY-MM-DD
  clear                     remove all filters
  show                      show the current filtered table
  segments                  list segment types with counts
  stats                     store count and amount contribution per segment
  help                      show this help
  quit                      exit"""


class DataDisplay:
    """Holds processed data and renders filtered tables for the command line."""

    def __init__(self):
        self.data = pd.DataFrame(columns=REQUIRED_COLUMNS)
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing and not df.empty:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        if not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
            data = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        self.data = data.reset_index(drop=True)
        self._segment = None
        self._start = None
        self._end = None

    # ------------------------------------------------------------------ #
    # Filters
    # ------------------------------------------------------------------ #
    def filter_by_segment(self, segment, df=None):
        source = self.data if df is None else df
        if source.empty:
            return source
        mask = source["segment"].astype(str).str.lower() == str(segment).strip().lower()
        return source[mask]

    def filter_by_date_range(self, start, end, df=None):
        source = self.data if df is None else df
        if source.empty:
            return source
        start_ts = pd.to_datetime(start) if start is not None else None
        end_ts = pd.to_datetime(end) if end is not None else None
        mask = pd.Series(True, index=source.index)
        if start_ts is not None:
            mask &= source["trans_date"] >= start_ts
        if end_ts is not None:
            mask &= source["trans_date"] <= end_ts
        return source[mask]

    def set_segment_filter(self, segment):
        """Set segment filter; returns True if the segment exists in the data."""
        if self.data.empty:
            return False
        names = self.data["segment"].astype(str).unique()
        matched = [n for n in names if n.lower() == str(segment).strip().lower()]
        if not matched:
            return False
        self._segment = matched[0]
        return True

    def set_date_filter(self, start, end):
        self._start = pd.to_datetime(start)
        self._end = pd.to_datetime(end)

    def clear_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    def filtered(self):
        result = self.data
        if self._segment is not None:
            result = self.filter_by_segment(self._segment, result)
        if self._start is not None or self._end is not None:
            result = self.filter_by_date_range(self._start, self._end, result)
        return result

    # ------------------------------------------------------------------ #
    # Rendering
    # ------------------------------------------------------------------ #
    def build_table(self, df=None):
        source = self.filtered() if df is None else df
        if source.empty:
            return pd.DataFrame(columns=list(TABLE_HEADERS.values()))
        table = source[[c for c in TABLE_HEADERS]].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = pd.to_numeric(table["monetary"], errors="coerce").round(2)
        table = table.rename(columns=TABLE_HEADERS)
        return table.reset_index(drop=True)

    def render(self, table):
        if table is None or table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def segment_stats_text(self, df=None):
        source = self.data if df is None else df
        if source.empty:
            return "No data available."
        total_stores = source["store_id"].nunique()
        total_amount = float(pd.to_numeric(source["amount"], errors="coerce").sum())
        stats = (
            source.groupby("segment")
            .agg(stores=("store_id", "nunique"), amount=("amount", "sum"))
            .reset_index()
        )
        stats["store_proportion"] = stats["stores"] / max(total_stores, 1)
        stats["amount_proportion"] = stats["amount"] / total_amount if total_amount else 0.0
        stats = stats.sort_values("stores", ascending=False)
        stats["store_proportion"] = stats["store_proportion"].map(lambda x: f"{x:.2%}")
        stats["amount_proportion"] = stats["amount_proportion"].map(lambda x: f"{x:.2%}")
        return stats[["segment", "stores", "store_proportion", "amount_proportion"]].to_string(
            index=False
        )

    # ------------------------------------------------------------------ #
    # Interaction
    # ------------------------------------------------------------------ #
    def run_interactive(self, input_func=input, output_func=print):
        output_func(HELP_TEXT)
        output_func(self.render(self.build_table()))
        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            if not line:
                continue

            parts = line.split()
            cmd = parts[0].lower()
            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
            elif cmd == "segments":
                if self.data.empty:
                    output_func("No data loaded.")
                else:
                    output_func(self.data["segment"].value_counts().to_string())
            elif cmd == "stats":
                output_func(self.segment_stats_text())
            elif cmd == "segment":
                name = line[len(parts[0]):].strip()
                if not name:
                    output_func("Usage: segment <name>")
                    continue
                if self.set_segment_filter(name):
                    output_func(self.render(self.build_table()))
                else:
                    output_func(f"Unknown segment: {name}")
            elif cmd == "dates":
                if len(parts) != 3:
                    output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    self.set_date_filter(parts[1], parts[2])
                except (ValueError, TypeError):
                    output_func("Invalid date format. Use YYYY-MM-DD.")
                    continue
                output_func(self.render(self.build_table()))
            elif cmd == "clear":
                self.clear_filters()
                output_func(self.render(self.build_table()))
            elif cmd == "show":
                output_func(self.render(self.build_table()))
            else:
                output_func(f"Unknown command: {cmd}")
                output_func(HELP_TEXT)
        return None
