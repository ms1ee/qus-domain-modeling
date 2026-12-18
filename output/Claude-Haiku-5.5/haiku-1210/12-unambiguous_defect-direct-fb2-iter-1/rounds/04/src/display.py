"""Command-line display and interactive querying of processed store analytics."""

import pandas as pd

TABLE_SOURCE_COLUMNS = [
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

TABLE_RENAME = {"monetary": "avg_monthly_amount"}

HELP_TEXT = """Commands:
  show                          show the current filtered table
  segments                      show segment statistics (store and amount proportions)
  segment <name>                filter by segment type (e.g. High-Value Customer); no name clears it
  dates <YYYY-MM-DD> <YYYY-MM-DD>  filter transaction dates (inclusive); no dates clears it
  reset                         clear all filters
  help                          show this help
  quit                          exit"""


class DataDisplay:
    """Presents processed analytics as tables and supports interactive filtering."""

    def __init__(self):
        self._data = None

    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data

    def _require_loaded(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    def build_table(self, df=None) -> pd.DataFrame:
        """Return display table rows ordered by business group and transaction date."""
        self._require_loaded()
        data = self._data if df is None else df
        if data.empty:
            return pd.DataFrame(columns=[TABLE_RENAME.get(c, c) for c in TABLE_SOURCE_COLUMNS])

        table = data.sort_values(["biz_id", "trans_date"]).copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table[TABLE_SOURCE_COLUMNS].rename(columns=TABLE_RENAME)
        return table.reset_index(drop=True)

    def render(self, table: pd.DataFrame) -> str:
        if table is None or table.empty:
            return "(no rows)"
        return table.to_string(index=False, max_colwidth=120)

    def filter_by_segment(self, segment: str) -> pd.DataFrame:
        self._require_loaded()
        target = str(segment).strip().lower()
        mask = self._data["segment"].astype(str).str.strip().str.lower() == target
        return self._data[mask]

    def filter_by_date_range(self, start, end) -> pd.DataFrame:
        self._require_loaded()
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        dates = self._data["trans_date"]
        mask = (dates >= start_ts) & (dates <= end_ts)
        return self._data[mask]

    def segment_statistics(self) -> pd.DataFrame:
        """Store count and transaction amount contribution per segment type."""
        self._require_loaded()
        data = self._data
        columns = ["segment", "store_count", "store_ratio", "total_amount", "amount_ratio"]
        if data.empty:
            return pd.DataFrame(columns=columns)

        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        stats = data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            total_amount=("amount", "sum"),
        ).reset_index()
        stats["store_ratio"] = (stats["store_count"] / total_stores).round(4)
        if total_amount > 0:
            stats["amount_ratio"] = (stats["total_amount"] / total_amount).round(4)
        else:
            stats["amount_ratio"] = 0.0
        stats["total_amount"] = stats["total_amount"].round(2)
        return stats.sort_values("store_count", ascending=False)[columns].reset_index(drop=True)

    def _apply_filters(self, segment, start, end) -> pd.DataFrame:
        data = self._data
        if segment is not None:
            data = data[data["segment"].astype(str).str.lower() == segment.lower()]
        if start is not None and end is not None:
            mask = (data["trans_date"] >= start) & (data["trans_date"] <= end)
            data = data[mask]
        return data

    def _match_segment(self, name: str):
        target = name.strip().lower()
        for seg in sorted(self._data["segment"].dropna().astype(str).unique()):
            if seg.lower() == target:
                return seg
        return None

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive loop supporting segment and date-range filters with live table updates."""
        self._require_loaded()
        segment = None
        start = None
        end = None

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

            cmd, _, arg = line.partition(" ")
            cmd = cmd.lower()
            arg = arg.strip()

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
                continue
            elif cmd == "segments":
                output_func(self.render(self.segment_statistics()))
                continue
            elif cmd == "segment":
                if not arg:
                    segment = None
                else:
                    matched = self._match_segment(arg)
                    if matched is None:
                        available = ", ".join(sorted(self._data["segment"].dropna().astype(str).unique()))
                        output_func(f"Unknown segment '{arg}'. Available: {available}")
                        continue
                    segment = matched
            elif cmd == "dates":
                parts = arg.split()
                if not parts:
                    start = None
                    end = None
                elif len(parts) == 2:
                    try:
                        new_start = pd.to_datetime(parts[0])
                        new_end = pd.to_datetime(parts[1])
                    except (ValueError, TypeError):
                        output_func("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    if new_start > new_end:
                        output_func("Start date must not be after end date.")
                        continue
                    start, end = new_start, new_end
                else:
                    output_func("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
            elif cmd == "reset":
                segment = None
                start = None
                end = None
            elif cmd == "show":
                pass
            else:
                output_func(f"Unknown command '{cmd}'. Type 'help' for options.")
                continue

            filtered = self._apply_filters(segment, start, end)
            output_func(self.render(self.build_table(filtered)))
            date_text = "all" if start is None else f"{start:%Y-%m-%d} to {end:%Y-%m-%d}"
            output_func(
                f"{len(filtered)} row(s) | segment: {segment or 'all'} | dates: {date_text}"
            )
