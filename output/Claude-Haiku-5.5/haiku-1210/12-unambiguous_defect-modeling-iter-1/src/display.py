"""Command-line display and interactive querying of processed store data."""

from dataclasses import dataclass
from typing import Optional

import pandas as pd

REQUIRED_PROCESSED_COLUMNS = [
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

REPORT_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "avg_monthly_amount",
    "value_tag",
    "detail_link",
]

DISPLAY_HEADERS = {
    "biz_id": "Business Group",
    "trans_date": "Trans Date",
    "store_id": "Store ID",
    "brand_name": "Brand",
    "org_path": "Org Path",
    "private_domain_type": "Private Domain Type",
    "segment": "RFM Segment",
    "avg_monthly_amount": "Avg Monthly Amount",
    "value_tag": "Value Tag",
    "detail_link": "Data Detail Link",
}

HELP_TEXT = """Commands:
  show                          show the current (filtered) table
  segments                      show segment type statistics
  segment <segment name>        filter by RFM segment type (e.g. High-Value Customer)
  dates <start> <end>           filter by transaction date range (YYYY-MM-DD); use - for open end
  clear                         remove all filters
  help                          show this help
  quit                          exit"""


@dataclass
class FilterCriteria:
    """Filters applied to the result table."""

    segment_type: Optional[str] = None
    start_date: Optional[pd.Timestamp] = None
    end_date: Optional[pd.Timestamp] = None


class DataDisplay:
    """Renders the processed data as a table and supports interactive filtering."""

    def __init__(self):
        self.data = None
        self.criteria = FilterCriteria()

    def load_processed_data(self, df):
        missing = [c for c in REQUIRED_PROCESSED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce").dt.normalize()
        self.data = data.reset_index(drop=True)
        self.criteria = FilterCriteria()

    def _ensure_loaded(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    def segment_types(self):
        self._ensure_loaded()
        return sorted(self.data["segment"].dropna().unique().tolist())

    def build_report(self, df):
        """Convert processed rows into ReportRow-shaped rows sorted by biz_id and trans_date."""
        if df.empty:
            return pd.DataFrame(columns=REPORT_COLUMNS)
        report = pd.DataFrame(
            {
                "biz_id": df["biz_id"].values,
                "trans_date": df["trans_date"].values,
                "store_id": df["store_id"].values,
                "brand_name": df["brand_name"].values,
                "org_path": df["org_path"].values,
                "private_domain_type": df["private_domain_type"].values,
                "segment": df["segment"].values,
                "avg_monthly_amount": df["monetary"].values,
                "value_tag": df["value_tag"].values,
                "detail_link": df["detail_link"].values,
            }
        )
        report = report.sort_values(["biz_id", "trans_date", "store_id"], kind="mergesort")
        return report.reset_index(drop=True)

    def apply_filters(self, segment=None, start_date=None, end_date=None):
        """Apply the given filters (replacing previous ones) and return the report table."""
        self._ensure_loaded()
        start = pd.Timestamp(start_date).normalize() if start_date is not None else None
        end = pd.Timestamp(end_date).normalize() if end_date is not None else None
        self.criteria = FilterCriteria(segment_type=segment, start_date=start, end_date=end)
        return self.current_report()

    def current_report(self):
        self._ensure_loaded()
        df = self.data
        crit = self.criteria
        if crit.segment_type:
            df = df[df["segment"].astype(str).str.lower() == crit.segment_type.strip().lower()]
        if crit.start_date is not None:
            df = df[df["trans_date"] >= crit.start_date]
        if crit.end_date is not None:
            df = df[df["trans_date"] <= crit.end_date]
        return self.build_report(df)

    def clear_filters(self):
        self.criteria = FilterCriteria()
        return self.current_report()

    def format_report(self, report):
        if report.empty:
            return "No rows match the current filters."
        out = report.copy()
        out["trans_date"] = pd.to_datetime(out["trans_date"]).dt.strftime("%Y-%m-%d")
        out["avg_monthly_amount"] = out["avg_monthly_amount"].astype(float).round(2)
        out = out.rename(columns=DISPLAY_HEADERS)
        return out.to_string(index=False)

    def segment_statistics(self):
        """Store count and amount contribution proportions per segment type."""
        self._ensure_loaded()
        df = self.data
        store_seg = df.drop_duplicates(subset=["store_id"])[["store_id", "segment"]]
        store_counts = store_seg.groupby("segment").size()
        amounts = df.groupby("segment")["amount"].sum()
        total_stores = float(store_counts.sum())
        total_amount = float(amounts.sum())

        stats = pd.DataFrame(
            {
                "store_count": store_counts,
                "amount": amounts,
            }
        ).fillna(0)
        stats["store_count_proportion"] = (
            stats["store_count"] / total_stores if total_stores else 0.0
        )
        stats["amount_contribution_proportion"] = (
            stats["amount"] / total_amount if total_amount else 0.0
        )
        stats.index.name = "segment"
        stats = stats.sort_values("store_count", ascending=False).reset_index()
        return stats

    def format_segment_statistics(self):
        stats = self.segment_statistics()
        out = stats.copy()
        out["store_count_proportion"] = (out["store_count_proportion"] * 100).round(2).astype(str) + "%"
        out["amount_contribution_proportion"] = (
            (out["amount_contribution_proportion"] * 100).round(2).astype(str) + "%"
        )
        out["amount"] = out["amount"].round(2)
        return out.to_string(index=False)

    def show(self):
        print(self.format_report(self.current_report()))

    @staticmethod
    def _parse_date(text):
        if text in ("-", ""):
            return None
        parsed = pd.to_datetime(text, errors="coerce")
        if pd.isna(parsed):
            raise ValueError(f"invalid date: {text!r} (expected YYYY-MM-DD)")
        return parsed

    def run_interactive(self, input_func=input, output_func=print):
        """Simple command loop for filtering and viewing results."""
        self._ensure_loaded()
        output_func(HELP_TEXT)
        self.show()

        while True:
            try:
                line = input_func("\nquery> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            parts = line.strip().split(maxsplit=1)
            if not parts:
                continue
            command = parts[0].lower()
            argument = parts[1].strip() if len(parts) > 1 else ""

            try:
                if command in ("quit", "exit", "q"):
                    break
                elif command == "help":
                    output_func(HELP_TEXT)
                elif command == "show":
                    self.show()
                elif command == "segments":
                    output_func(self.format_segment_statistics())
                elif command == "segment":
                    if not argument:
                        output_func("Usage: segment <segment name>")
                        continue
                    matches = [s for s in self.segment_types() if s.lower() == argument.lower()]
                    if not matches:
                        output_func(f"Unknown segment type. Available: {self.segment_types()}")
                        continue
                    self.apply_filters(
                        segment=matches[0],
                        start_date=self.criteria.start_date,
                        end_date=self.criteria.end_date,
                    )
                    self.show()
                elif command == "dates":
                    tokens = argument.split()
                    if len(tokens) != 2:
                        output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                        continue
                    start = self._parse_date(tokens[0])
                    end = self._parse_date(tokens[1])
                    self.apply_filters(
                        segment=self.criteria.segment_type,
                        start_date=start,
                        end_date=end,
                    )
                    self.show()
                elif command == "clear":
                    self.clear_filters()
                    self.show()
                else:
                    output_func(f"Unknown command: {command}. Type 'help' for options.")
            except ValueError as exc:
                output_func(f"Error: {exc}")
        output_func("Goodbye.")
