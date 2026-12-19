"""Command-line tabular display and interactive filtering of processed store data."""

from dataclasses import dataclass
from typing import Optional

import pandas as pd


SEGMENT_TYPES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

REQUIRED_PROCESSED_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "amount",
    "monetary",
    "value_tag",
    "detail_link",
]

REPORT_HEADERS = {
    "biz_id": "Business Group",
    "trans_date": "Transaction Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "avg_monthly_amount": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}


@dataclass
class FilterCriteria:
    """Filter by segment type and/or inclusive transaction date range."""

    segment_type: Optional[str] = None
    start_date: Optional[object] = None
    end_date: Optional[object] = None


class DataDisplay:
    """Builds report rows, computes segment statistics and serves interactive queries."""

    def __init__(self):
        self.processed_df = None
        self.report_df = None
        self.criteria = FilterCriteria()

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        missing = [col for col in REQUIRED_PROCESSED_COLUMNS if col not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        self.processed_df = df.copy()
        self.report_df = self._build_report(self.processed_df)
        self.criteria = FilterCriteria()

    @staticmethod
    def _build_report(df):
        report = pd.DataFrame(
            {
                "biz_id": df["biz_id"].astype(str),
                "trans_date": pd.to_datetime(df["trans_date"]),
                "store_id": df["store_id"],
                "brand_name": df["brand_name"],
                "org_path": df["org_path"],
                "private_domain_type": df["private_domain_type"],
                "segment": df["segment"],
                "avg_monthly_amount": pd.to_numeric(df["monetary"]).round(2),
                "value_tag": df["value_tag"],
                "detail_link": df["detail_link"],
            }
        )
        report = report.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return report.reset_index(drop=True)

    def _ensure_loaded(self):
        if self.report_df is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    def set_filter(self, segment_type=None, start_date=None, end_date=None):
        """Set active filter criteria. Dates may be strings (YYYY-MM-DD) or date-like objects."""
        self._ensure_loaded()
        if segment_type is not None and segment_type not in SEGMENT_TYPES:
            raise ValueError(f"Unknown segment type: {segment_type}")

        start = pd.Timestamp(start_date) if start_date else None
        end = pd.Timestamp(end_date) if end_date else None
        if start is not None and end is not None and start > end:
            raise ValueError("start_date must not be later than end_date")

        self.criteria = FilterCriteria(
            segment_type=segment_type or None,
            start_date=start,
            end_date=end,
        )

    def filter_report(self, criteria=None):
        """Return report rows matching the criteria (defaults to the active criteria)."""
        self._ensure_loaded()
        crit = criteria or self.criteria
        df = self.report_df
        if crit.segment_type:
            df = df[df["segment"] == crit.segment_type]
        if crit.start_date is not None:
            df = df[df["trans_date"] >= pd.Timestamp(crit.start_date)]
        if crit.end_date is not None:
            end_exclusive = pd.Timestamp(crit.end_date) + pd.Timedelta(days=1)
            df = df[df["trans_date"] < end_exclusive]
        return df.reset_index(drop=True)

    def segment_statistics(self):
        """Store count and transaction amount proportions for each segment type."""
        self._ensure_loaded()
        df = self.processed_df
        total_stores = df["store_id"].nunique()
        total_amount = float(pd.to_numeric(df["amount"]).sum())

        rows = []
        for segment in SEGMENT_TYPES:
            subset = df[df["segment"] == segment]
            store_count = subset["store_id"].nunique()
            amount = float(pd.to_numeric(subset["amount"]).sum())
            rows.append(
                {
                    "segment": segment,
                    "store_count": store_count,
                    "store_count_proportion": (
                        store_count / total_stores if total_stores else 0.0
                    ),
                    "amount": round(amount, 2),
                    "amount_contribution_proportion": (
                        amount / total_amount if total_amount else 0.0
                    ),
                }
            )
        return pd.DataFrame(rows)

    @staticmethod
    def format_table(df):
        """Render report rows as a text table."""
        if df is None or df.empty:
            return "No matching records."
        display = df.copy()
        display["trans_date"] = pd.to_datetime(display["trans_date"]).dt.strftime("%Y-%m-%d")
        display["avg_monthly_amount"] = display["avg_monthly_amount"].map(
            lambda v: f"{v:,.2f}"
        )
        display = display[list(REPORT_HEADERS.keys())].rename(columns=REPORT_HEADERS)
        return display.to_string(index=False)

    def print_report(self, df=None, output_func=print):
        """Print the given rows (or the currently filtered rows)."""
        if df is None:
            df = self.filter_report()
        output_func(self.format_table(df))
        output_func(f"Rows: {len(df)}")

    def _print_help(self, output_func):
        output_func("Commands:")
        output_func("  show                       - show the current filtered table")
        output_func("  segment <name|all>         - filter by segment type, e.g. segment High-Value Customer")
        output_func("  dates <start> <end>        - filter by date range (YYYY-MM-DD), or 'dates all' to clear")
        output_func("  clear                      - clear all filters")
        output_func("  stats                      - show segment statistics")
        output_func("  segments                   - list segment types")
        output_func("  help                       - show this help")
        output_func("  quit                       - exit")

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop; the table refreshes after each filter change."""
        self._ensure_loaded()
        output_func("Interactive query mode. Type 'help' for commands.")
        self.print_report(output_func=output_func)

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

            command, _, argument = line.partition(" ")
            command = command.lower()
            argument = argument.strip()

            try:
                if command in ("quit", "exit"):
                    break
                elif command == "help":
                    self._print_help(output_func)
                elif command == "show":
                    self.print_report(output_func=output_func)
                elif command == "clear":
                    self.set_filter()
                    self.print_report(output_func=output_func)
                elif command == "segment":
                    if not argument or argument.lower() == "all":
                        self.set_filter(
                            None,
                            self.criteria.start_date,
                            self.criteria.end_date,
                        )
                    else:
                        matched = [s for s in SEGMENT_TYPES if s.lower() == argument.lower()]
                        if not matched:
                            output_func(f"Unknown segment type: {argument}")
                            self._print_segment_list(output_func)
                            continue
                        self.set_filter(
                            matched[0],
                            self.criteria.start_date,
                            self.criteria.end_date,
                        )
                    self.print_report(output_func=output_func)
                elif command == "dates":
                    parts = argument.split()
                    if argument.lower() == "all" or not parts:
                        self.set_filter(self.criteria.segment_type)
                    elif len(parts) == 2:
                        self.set_filter(self.criteria.segment_type, parts[0], parts[1])
                    else:
                        output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                        continue
                    self.print_report(output_func=output_func)
                elif command == "stats":
                    output_func(self.segment_statistics().to_string(index=False))
                elif command == "segments":
                    self._print_segment_list(output_func)
                else:
                    output_func(f"Unknown command: {command}. Type 'help' for commands.")
            except (ValueError, TypeError) as exc:
                output_func(f"Error: {exc}")

    @staticmethod
    def _print_segment_list(output_func):
        output_func("Segment types:")
        for name in SEGMENT_TYPES:
            output_func(f"  - {name}")
