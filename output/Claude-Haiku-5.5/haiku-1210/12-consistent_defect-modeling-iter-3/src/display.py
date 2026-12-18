"""Command-line tabular display, segment statistics and interactive querying."""

import pandas as pd

TABLE_COLUMNS = [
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

TABLE_HEADERS = {
    "biz_id": "biz_id",
    "trans_date": "trans_date",
    "store_id": "store_id",
    "brand_name": "brand",
    "org_path": "org_path",
    "private_domain_type": "private_domain_type",
    "segment": "rfm_segment",
    "monetary": "avg_monthly_amount",
    "value_tag": "value_tag",
    "detail_link": "data_detail_link",
}

STAT_COLUMNS = [
    "segment",
    "store_count",
    "store_count_proportion",
    "amount_total",
    "amount_contribution_proportion",
]

HELP_TEXT = """Commands:
  help                         show this help
  show                         show the table with current filters
  segments                     list available RFM segment types
  segment <name>               filter by segment type (e.g. segment High-Value Customer)
  segment all                  clear the segment filter
  dates <start> <end>          filter by transaction date range (YYYY-MM-DD, use - to skip a bound)
  reset                        clear all filters
  stats                        show segment statistics (store and amount proportions)
  quit | exit                  leave the program"""


class DataDisplay:
    """Displays processed store analytics and supports interactive filtering."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._criteria = {"segment": None, "start": None, "end": None}

    # ------------------------------------------------------------ loading
    def load_processed_data(self, df):
        data = df.copy() if df is not None else pd.DataFrame()
        if not data.empty:
            if "trans_date" in data.columns:
                data["trans_date"] = pd.to_datetime(data["trans_date"])
                sort_cols = [c for c in ["biz_id", "trans_date"] if c in data.columns]
                data = data.sort_values(sort_cols, kind="mergesort")
            data = data.reset_index(drop=True)
        self._data = data
        self._criteria = {"segment": None, "start": None, "end": None}

    def get_data(self):
        return self._data

    # ------------------------------------------------------------ filtering
    def filter_by_segment(self, segment_type):
        """Set (or clear with None/'all') the segment filter and return filtered rows."""
        if segment_type is None or str(segment_type).strip().lower() in ("", "all"):
            self._criteria["segment"] = None
        else:
            self._criteria["segment"] = " ".join(str(segment_type).split())
        return self.apply_filters()

    def filter_by_date_range(self, start_date=None, end_date=None):
        """Set the date range filter (None clears a bound) and return filtered rows."""
        self._criteria["start"] = pd.to_datetime(start_date) if start_date is not None else None
        self._criteria["end"] = pd.to_datetime(end_date) if end_date is not None else None
        return self.apply_filters()

    def apply_filters(self):
        data = self._data
        if data.empty:
            return data.copy()
        mask = pd.Series(True, index=data.index)
        seg = self._criteria["segment"]
        if seg:
            mask &= data["segment"].astype(str).str.casefold() == seg.casefold()
        if self._criteria["start"] is not None:
            mask &= data["trans_date"] >= self._criteria["start"]
        if self._criteria["end"] is not None:
            mask &= data["trans_date"] <= self._criteria["end"]
        return data[mask].reset_index(drop=True)

    def reset_filters(self):
        self._criteria = {"segment": None, "start": None, "end": None}
        return self.apply_filters()

    # ------------------------------------------------------------ tables
    def build_table(self, df=None):
        """Return the display table: rows by biz_id and trans_date, detail link last."""
        data = self.apply_filters() if df is None else df
        if data.empty:
            return pd.DataFrame(columns=[TABLE_HEADERS[c] for c in TABLE_COLUMNS])
        table = data[TABLE_COLUMNS].copy()
        table = table.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns=TABLE_HEADERS)
        return table.reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "(no rows match the current filters)"
        return table.to_string(index=False)

    # ------------------------------------------------------------ statistics
    def segment_statistics(self, df=None):
        """Store count and transaction amount proportions per segment type."""
        data = self._data if df is None else df
        if data.empty:
            return pd.DataFrame(columns=STAT_COLUMNS)

        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        grouped = (
            data.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_total=("amount", "sum"))
            .reset_index()
        )
        grouped["store_count_proportion"] = (grouped["store_count"] / total_stores).round(4)
        if total_amount > 0:
            grouped["amount_contribution_proportion"] = (
                grouped["amount_total"] / total_amount
            ).round(4)
        else:
            grouped["amount_contribution_proportion"] = 0.0
        grouped["amount_total"] = grouped["amount_total"].round(2)
        return grouped[STAT_COLUMNS].sort_values("store_count", ascending=False).reset_index(drop=True)

    def render_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            return "(no segment statistics available)"
        return stats.to_string(index=False)

    def available_segments(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().astype(str).unique().tolist())

    # ------------------------------------------------------------ interaction
    def _parse_date(self, text):
        if text is None or text == "-":
            return None
        return pd.to_datetime(text, format="%Y-%m-%d")

    def run_interactive(self, input_func=input, output_func=print):
        output_func("Store operations analytics - type 'help' for commands.")
        output_func(self.render_table())
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            parts = line.strip().split()
            if not parts:
                continue
            cmd = parts[0].lower()
            args = parts[1:]

            if cmd in ("quit", "exit"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
            elif cmd == "show":
                output_func(self.render_table())
            elif cmd == "segments":
                segments = self.available_segments()
                output_func("\n".join(segments) if segments else "(no segments)")
            elif cmd == "stats":
                output_func(self.render_statistics())
            elif cmd == "segment":
                if not args:
                    output_func("Usage: segment <name> | segment all")
                    continue
                name = " ".join(args)
                self.filter_by_segment(name)
                known = {s.casefold() for s in self.available_segments()}
                if name.lower() != "all" and name.casefold() not in known:
                    output_func(f"Warning: unknown segment '{name}', no rows will match.")
                output_func(self.render_table())
            elif cmd == "dates":
                if len(args) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD|-> <end YYYY-MM-DD|->")
                    continue
                try:
                    start = self._parse_date(args[0])
                    end = self._parse_date(args[1])
                except (ValueError, TypeError):
                    output_func("Invalid date format, expected YYYY-MM-DD.")
                    continue
                self.filter_by_date_range(start, end)
                output_func(self.render_table())
            elif cmd == "reset":
                self.reset_filters()
                output_func(self.render_table())
            else:
                output_func(f"Unknown command '{cmd}'. Type 'help' for commands.")
