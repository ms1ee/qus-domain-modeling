"""Command-line tabular display and interactive query for processed store data."""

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

TABLE_LABELS = {
    "biz_id": "biz_id",
    "trans_date": "trans_date",
    "store_id": "store_id",
    "brand_name": "brand",
    "org_path": "org_path",
    "private_domain_type": "private_domain_type",
    "segment": "rfm_segment",
    "monetary": "avg_monthly_amount",
    "value_tag": "value_tag",
    "detail_link": "Data Detail Link",
}

HELP_TEXT = """Commands:
  show                      show the current table
  segments                  show segment statistics
  segment <type>            filter by segment type (e.g. segment High-Value Customer)
  segment                   clear segment filter
  dates <start> <end>       filter by transaction date range (YYYY-MM-DD)
  dates                     clear date filter
  reset                     clear all filters
  help                      show this help
  quit / exit               leave the interactive query"""


class DataDisplay:
    """Presents processed store data as tables and supports interactive queries."""

    def __init__(self):
        self.data = pd.DataFrame(columns=REQUIRED_COLUMNS)
        self.active_segment = None
        self.active_start = None
        self.active_end = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data must not be None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError("processed data is missing columns: {}".format(missing))
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        self.data = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        self.active_segment = None
        self.active_start = None
        self.active_end = None

    # ------------------------------------------------------------ statistics
    def segment_statistics(self):
        """Store count and transaction amount contribution per segment type."""
        columns = [
            "segment",
            "store_count",
            "store_ratio",
            "amount_total",
            "amount_ratio",
        ]
        if self.data.empty:
            return pd.DataFrame(columns=columns)

        store_counts = self.data.groupby("segment")["store_id"].nunique()
        amounts = self.data.groupby("segment")["amount"].sum()
        total_stores = self.data["store_id"].nunique()
        total_amount = float(self.data["amount"].sum())

        stats = pd.DataFrame(
            {
                "segment": store_counts.index,
                "store_count": store_counts.values,
                "store_ratio": (store_counts / total_stores).round(4).values,
                "amount_total": amounts.round(2).values,
                "amount_ratio": (
                    amounts / total_amount if total_amount else amounts * 0.0
                ).round(4).values,
            }
        )
        return stats.sort_values("store_count", ascending=False).reset_index(drop=True)

    # --------------------------------------------------------------- filters
    def filter_by_segment(self, segment, df=None):
        source = self.data if df is None else df
        if source.empty or segment is None:
            return source
        target = segment.strip().lower()
        return source[source["segment"].astype(str).str.lower() == target]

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
            mask &= source["trans_date"] < end_ts + pd.Timedelta(days=1)
        return source[mask]

    def set_segment_filter(self, segment):
        self.active_segment = segment.strip() if segment and segment.strip() else None

    def set_date_filter(self, start, end):
        start_ts = pd.to_datetime(start) if start else None
        end_ts = pd.to_datetime(end) if end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("start date is after end date")
        self.active_start = start_ts
        self.active_end = end_ts

    def clear_filters(self):
        self.active_segment = None
        self.active_start = None
        self.active_end = None

    def get_filtered_data(self):
        view = self.data
        if self.active_segment:
            view = self.filter_by_segment(self.active_segment, view)
        if self.active_start is not None or self.active_end is not None:
            view = self.filter_by_date_range(
                self.active_start, self.active_end, view
            )
        return view

    # ---------------------------------------------------------------- output
    def build_table(self, df=None):
        source = self.data if df is None else df
        if source.empty:
            return pd.DataFrame(columns=[TABLE_LABELS[c] for c in TABLE_COLUMNS])
        table = source.sort_values(["biz_id", "trans_date"])[TABLE_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns=TABLE_LABELS)
        return table.reset_index(drop=True)

    def render(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No records match the current query."
        return table.to_string(index=False)

    def render_statistics(self):
        stats = self.segment_statistics()
        if stats.empty:
            return "No segment statistics available."
        return stats.to_string(index=False)

    def describe_filters(self):
        parts = []
        if self.active_segment:
            parts.append("segment={}".format(self.active_segment))
        if self.active_start is not None:
            parts.append("start={}".format(self.active_start.strftime("%Y-%m-%d")))
        if self.active_end is not None:
            parts.append("end={}".format(self.active_end.strftime("%Y-%m-%d")))
        return ", ".join(parts) if parts else "none"

    # ------------------------------------------------------------ interactive
    def run_interactive(self, input_func=input, output_func=print):
        output_func("Interactive query. Type 'help' for commands.")
        output_func(self.render(self.get_filtered_data()))
        while True:
            try:
                line = input_func("query> ")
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
                output_func(HELP_TEXT)
            elif cmd == "show":
                output_func(self.render(self.get_filtered_data()))
            elif cmd == "segments":
                output_func(self.render_statistics())
            elif cmd == "segment":
                name = line[len(parts[0]):].strip()
                self.set_segment_filter(name if name else None)
                output_func(self.render(self.get_filtered_data()))
            elif cmd == "dates":
                if len(parts) == 1:
                    self.active_start = None
                    self.active_end = None
                elif len(parts) == 3:
                    try:
                        self.set_date_filter(parts[1], parts[2])
                    except (ValueError, TypeError) as exc:
                        output_func("Invalid date range: {}".format(exc))
                        continue
                else:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                output_func(self.render(self.get_filtered_data()))
            elif cmd == "reset":
                self.clear_filters()
                output_func(self.render(self.get_filtered_data()))
            else:
                output_func("Unknown command: {}. Type 'help'.".format(cmd))
                continue
            output_func("[filters: {}]".format(self.describe_filters()))
