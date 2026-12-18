"""Command-line tabular display and interactive querying of processed store data."""

import pandas as pd

TABLE_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "rfm_segment",
    "avg_monthly_amount",
    "value_tag",
    "detail_link",
]

STAT_COLUMNS = [
    "segment",
    "store_count",
    "store_count_proportion",
    "amount",
    "amount_contribution_proportion",
]

HELP_TEXT = """Commands:
  segment <name>            filter by RFM segment type (e.g. High-Value Customer)
  segment all               clear segment filter
  dates <start> <end>       filter by transaction date range (YYYY-MM-DD)
  dates all                 clear date filter
  segments                  list available segment types
  stats                     show segment statistics
  show                      show the table with current filters
  reset                     clear all filters
  help                      show this help
  quit                      exit"""


class DataDisplay:
    """Holds processed data and renders filtered tables and statistics."""

    def __init__(self):
        self._data = pd.DataFrame()
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        data = pd.DataFrame() if df is None else df.copy()
        if "trans_date" in data.columns and not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data
        self.reset_filters()

    # ------------------------------------------------------------ filtering
    def reset_filters(self):
        self._segment_filter = None
        self._start_date = None
        self._end_date = None

    def set_segment_filter(self, segment):
        self._segment_filter = segment if segment else None

    def set_date_range(self, start=None, end=None):
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        self._start_date = start_ts
        self._end_date = end_ts

    def filter_by_segment(self, segment):
        self.set_segment_filter(segment)
        return self.get_filtered_data()

    def filter_by_date_range(self, start, end):
        self.set_date_range(start, end)
        return self.get_filtered_data()

    def get_filtered_data(self):
        df = self._data
        if df.empty:
            return df.copy()
        mask = pd.Series(True, index=df.index)
        if self._segment_filter:
            mask &= df["segment"] == self._segment_filter
        if self._start_date is not None:
            mask &= df["trans_date"] >= self._start_date
        if self._end_date is not None:
            mask &= df["trans_date"] < self._end_date + pd.Timedelta(days=1)
        return df[mask].copy()

    def available_segments(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        return sorted(self._data["segment"].dropna().unique().tolist())

    # ------------------------------------------------------------- rendering
    def build_table(self, df=None):
        data = self.get_filtered_data() if df is None else df
        if data.empty:
            return pd.DataFrame(columns=TABLE_COLUMNS)
        table = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort").copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns={"segment": "rfm_segment", "monetary": "avg_monthly_amount"})
        return table[TABLE_COLUMNS].reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def segment_statistics(self, df=None):
        data = self._data if df is None else df
        if data.empty:
            return pd.DataFrame(columns=STAT_COLUMNS)
        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        stats = (
            data.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount=("amount", "sum"))
            .reset_index()
        )
        stats["store_count_proportion"] = stats["store_count"] / total_stores if total_stores else 0.0
        if total_amount:
            stats["amount_contribution_proportion"] = stats["amount"] / total_amount
        else:
            stats["amount_contribution_proportion"] = 0.0
        stats["store_count_proportion"] = stats["store_count_proportion"].astype(float).round(4)
        stats["amount_contribution_proportion"] = stats["amount_contribution_proportion"].astype(float).round(4)
        stats["amount"] = stats["amount"].astype(float).round(2)
        stats = stats.sort_values("store_count", ascending=False).reset_index(drop=True)
        return stats[STAT_COLUMNS]

    def render_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            return "No segment statistics available."
        shown = stats.copy()
        shown["store_count_proportion"] = (shown["store_count_proportion"] * 100).map("{:.2f}%".format)
        shown["amount_contribution_proportion"] = (
            shown["amount_contribution_proportion"] * 100
        ).map("{:.2f}%".format)
        return shown.to_string(index=False)

    def _filter_status(self):
        seg = self._segment_filter or "all"
        start = self._start_date.strftime("%Y-%m-%d") if self._start_date is not None else "any"
        end = self._end_date.strftime("%Y-%m-%d") if self._end_date is not None else "any"
        return f"[filters: segment={seg}, start={start}, end={end}]"

    # ----------------------------------------------------------- interaction
    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop; the table refreshes after every command."""
        output_func(HELP_TEXT)
        output_func("")
        output_func(self._filter_status())
        output_func(self.render_table())

        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("\nExit.")
                break

            command, _, arg = raw.strip().partition(" ")
            command = command.lower()
            arg = arg.strip()

            if command in ("quit", "exit", "q"):
                output_func("Exit.")
                break
            elif command == "help":
                output_func(HELP_TEXT)
                continue
            elif command == "segments":
                segments = self.available_segments()
                output_func("\n".join(segments) if segments else "No segments available.")
                continue
            elif command == "segment":
                if arg == "" or arg.lower() == "all":
                    self.set_segment_filter(None)
                elif arg not in self.available_segments():
                    output_func(f"Unknown segment '{arg}'. Use 'segments' to list valid names.")
                    continue
                else:
                    self.set_segment_filter(arg)
            elif command == "dates":
                parts = arg.split()
                if not parts or parts[0].lower() == "all":
                    self._start_date = None
                    self._end_date = None
                elif len(parts) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD> | dates all")
                    continue
                else:
                    try:
                        self.set_date_range(parts[0], parts[1])
                    except (ValueError, TypeError) as exc:
                        output_func(f"Invalid date range: {exc}")
                        continue
            elif command == "stats":
                output_func(self.render_statistics())
                continue
            elif command == "reset":
                self.reset_filters()
            elif command == "show":
                pass
            else:
                output_func(f"Unknown command '{command}'. Type 'help' for usage.")
                continue

            output_func(self._filter_status())
            output_func(self.render_table())
