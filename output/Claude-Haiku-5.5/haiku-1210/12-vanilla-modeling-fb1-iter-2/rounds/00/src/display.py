"""Command-line table display, segment statistics and interactive query."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import pandas as pd

from data_processor import SEGMENT_LABELS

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
    "trans_date": "Transaction Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Structure",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "monetary": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

HELP_TEXT = """Commands:
  show                       Show the current (filtered) table
  segments                   List available segment types
  segment <segment name>     Filter by RFM segment type (e.g. segment High-Value Customer)
  dates <YYYY-MM-DD> <YYYY-MM-DD>
                             Filter by transaction date range (inclusive)
  clear                      Clear all filters
  stats                      Show segment statistics (store and amount proportions)
  help                       Show this help
  quit                       Exit"""


@dataclass
class FilterCriteria:
    segment_type: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class DataDisplay:
    """Holds processed results, renders tables and runs the interactive query loop."""

    def __init__(self):
        self.data = pd.DataFrame(columns=REQUIRED_COLUMNS)
        self.criteria = FilterCriteria()

    def load_processed_data(self, df):
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort").reset_index(drop=True)
        self.criteria = FilterCriteria()
        print(
            f"Loaded {len(self.data)} transaction rows for "
            f"{self.data['store_id'].nunique()} high-value stores."
        )
        self.print_table()
        self.print_statistics()

    def filtered_data(self):
        df = self.data
        criteria = self.criteria
        if criteria.segment_type:
            df = df[df["segment"] == criteria.segment_type]
        if criteria.start_date is not None:
            df = df[df["trans_date"] >= pd.Timestamp(criteria.start_date)]
        if criteria.end_date is not None:
            df = df[df["trans_date"] < pd.Timestamp(criteria.end_date) + pd.Timedelta(days=1)]
        return df

    def apply_segment_filter(self, segment_type):
        self.criteria.segment_type = segment_type

    def apply_date_filter(self, start_text, end_text):
        start = datetime.strptime(start_text, "%Y-%m-%d")
        end = datetime.strptime(end_text, "%Y-%m-%d")
        if start > end:
            raise ValueError("start date must not be later than end date")
        self.criteria.start_date = start
        self.criteria.end_date = end

    def clear_filters(self):
        self.criteria = FilterCriteria()

    def render_table(self, df=None):
        if df is None:
            df = self.filtered_data()
        if df.empty:
            return pd.DataFrame(columns=list(TABLE_HEADERS.values()))
        out = df.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")[list(TABLE_HEADERS.keys())].copy()
        out["trans_date"] = out["trans_date"].dt.strftime("%Y-%m-%d")
        out["monetary"] = out["monetary"].astype(float).round(2)
        return out.rename(columns=TABLE_HEADERS).reset_index(drop=True)

    def segment_statistics(self, df=None):
        """Store count proportion and amount contribution proportion per segment."""
        if df is None:
            df = self.data
        total_stores = df["store_id"].nunique() if not df.empty else 0
        total_amount = float(df["amount"].sum()) if not df.empty else 0.0
        rows = []
        for label in SEGMENT_LABELS:
            sub = df[df["segment"] == label]
            store_count = sub["store_id"].nunique() if not sub.empty else 0
            amount = float(sub["amount"].sum()) if not sub.empty else 0.0
            rows.append(
                {
                    "segment": label,
                    "store_count": store_count,
                    "store_count_proportion": store_count / total_stores if total_stores else 0.0,
                    "amount": amount,
                    "amount_contribution_proportion": amount / total_amount if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows)

    def _format_statistics(self, stats):
        shown = stats.copy()
        shown["store_count_proportion"] = (shown["store_count_proportion"] * 100).round(2).astype(str) + "%"
        shown["amount_contribution_proportion"] = (
            (shown["amount_contribution_proportion"] * 100).round(2).astype(str) + "%"
        )
        shown["amount"] = shown["amount"].round(2)
        return shown.rename(
            columns={
                "segment": "Segment",
                "store_count": "Store Count",
                "store_count_proportion": "Store Share",
                "amount": "Amount",
                "amount_contribution_proportion": "Amount Share",
            }
        )

    def print_table(self):
        df = self.filtered_data()
        print()
        print(f"Filters -> segment: {self.criteria.segment_type or 'ALL'}, "
              f"start: {self._fmt_date(self.criteria.start_date)}, "
              f"end: {self._fmt_date(self.criteria.end_date)}")
        table = self.render_table(df)
        with pd.option_context("display.max_rows", None, "display.max_columns", None,
                               "display.width", 300, "display.max_colwidth", None):
            print(table.to_string(index=False))
        print(f"{len(df)} row(s) shown.")

    def print_statistics(self):
        stats = self.segment_statistics()
        print()
        print("Segment statistics:")
        with pd.option_context("display.max_columns", None, "display.width", 200):
            print(self._format_statistics(stats).to_string(index=False))
        print()

    @staticmethod
    def _fmt_date(value):
        return value.strftime("%Y-%m-%d") if value is not None else "ANY"

    def run_interactive(self, input_func=input):
        print(HELP_TEXT)
        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            command, _, argument = line.partition(" ")
            command = command.lower()
            argument = argument.strip()

            if command in ("quit", "exit", "q"):
                break
            elif command == "help":
                print(HELP_TEXT)
            elif command == "show":
                self.print_table()
            elif command == "segments":
                for label in SEGMENT_LABELS:
                    print(f"  {label}")
            elif command == "segment":
                if not argument:
                    print("Usage: segment <segment name>")
                    continue
                matched = [s for s in SEGMENT_LABELS if s.lower() == argument.lower()]
                if not matched:
                    print(f"Unknown segment '{argument}'. Use 'segments' to list valid names.")
                    continue
                self.apply_segment_filter(matched[0])
                self.print_table()
            elif command == "dates":
                parts = argument.split()
                if len(parts) != 2:
                    print("Usage: dates <YYYY-MM-DD> <YYYY-MM-DD>")
                    continue
                try:
                    self.apply_date_filter(parts[0], parts[1])
                except ValueError as exc:
                    print(f"Invalid date range: {exc}")
                    continue
                self.print_table()
            elif command == "clear":
                self.clear_filters()
                self.print_table()
            elif command == "stats":
                self.print_statistics()
            else:
                print(f"Unknown command '{command}'. Type 'help' for the command list.")
