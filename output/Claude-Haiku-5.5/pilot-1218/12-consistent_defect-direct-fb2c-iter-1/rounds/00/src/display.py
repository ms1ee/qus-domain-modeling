"""Command-line tabular display, filtering, segment statistics and interactive queries."""

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "amount", "monetary", "value_tag", "detail_link",
]

TABLE_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "rfm_segment", "avg_monthly_amount", "value_tag", "detail_link",
]

HELP_TEXT = """Commands:
  all                         show all records
  segment <name>              filter by RFM segment (e.g. High-Value Customer)
  dates <start> <end>         filter by transaction date range (YYYY-MM-DD, use - to skip a bound)
  stats                       show segment statistics
  help                        show this help
  quit                        exit"""


class DataDisplay:
    """Presents processed store-transaction data in tabular form."""

    def __init__(self):
        self._df = None

    def load_processed_data(self, df):
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Missing required columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._df = data.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)

    def _data(self):
        if self._df is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")
        return self._df

    def build_table(self, df=None):
        """Formatted table: rows by biz_id and trans_date, with the detail link last."""
        data = self._data() if df is None else df
        if data.empty:
            return pd.DataFrame(columns=TABLE_COLUMNS)
        table = data[[
            "biz_id", "trans_date", "store_id", "brand_name", "org_path",
            "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
        ]].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        table = table.rename(columns={
            "segment": "rfm_segment",
            "monetary": "avg_monthly_amount",
        })
        table = table.sort_values(["biz_id", "trans_date"]).reset_index(drop=True)
        return table[TABLE_COLUMNS]

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No matching records."
        return table.to_string(index=False)

    def show(self, df=None):
        print(self.render_table(df))

    def filter_by_segment(self, segment, df=None):
        data = self._data() if df is None else df
        target = str(segment).strip().lower()
        mask = data["segment"].astype(str).str.strip().str.lower() == target
        return data[mask].copy()

    def filter_by_date_range(self, start=None, end=None, df=None):
        data = self._data() if df is None else df
        mask = pd.Series(True, index=data.index)
        if start:
            mask &= data["trans_date"] >= pd.to_datetime(start)
        if end:
            mask &= data["trans_date"] <= pd.to_datetime(end)
        return data[mask].copy()

    def segment_statistics(self):
        """Store count proportion and transaction amount contribution per segment."""
        data = self._data()
        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        stats = data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        stats["store_ratio"] = np.where(
            total_stores > 0, stats["store_count"] / max(total_stores, 1), 0.0
        )
        stats["amount_ratio"] = np.where(
            total_amount > 0, stats["amount_total"] / (total_amount if total_amount else 1.0), 0.0
        )
        stats["store_ratio"] = stats["store_ratio"].round(4)
        stats["amount_ratio"] = stats["amount_ratio"].round(4)
        stats["amount_total"] = stats["amount_total"].round(2)
        return stats.sort_values("store_count", ascending=False).reset_index(drop=True)

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop; each command re-renders the filtered table."""
        output_func(HELP_TEXT)
        self.show()
        while True:
            try:
                line = input_func("query> ")
            except EOFError:
                break
            if line is None:
                break
            parts = line.strip().split(maxsplit=1)
            if not parts:
                continue
            cmd = parts[0].lower()
            arg = parts[1] if len(parts) > 1 else ""

            if cmd in ("quit", "exit", "q"):
                break
            elif cmd == "help":
                output_func(HELP_TEXT)
            elif cmd == "all":
                output_func(self.render_table())
            elif cmd == "segment":
                if not arg:
                    output_func("Usage: segment <name>")
                    continue
                output_func(self.render_table(self.filter_by_segment(arg)))
            elif cmd == "dates":
                tokens = arg.split()
                if len(tokens) != 2:
                    output_func("Usage: dates <start> <end>")
                    continue
                start = None if tokens[0] == "-" else tokens[0]
                end = None if tokens[1] == "-" else tokens[1]
                try:
                    output_func(self.render_table(self.filter_by_date_range(start, end)))
                except (ValueError, TypeError):
                    output_func("Invalid date format, use YYYY-MM-DD.")
            elif cmd == "stats":
                output_func(self.segment_statistics().to_string(index=False))
            else:
                output_func(f"Unknown command: {cmd}. Type 'help' for options.")
