"""Command-line tabular display, segment statistics and interactive querying."""

import pandas as pd


class DataDisplay:
    """Presents processed high-value store data and supports interactive filtering."""

    REQUIRED_COLUMNS = [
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
        "biz_id": "Business Group",
        "trans_date": "Transaction Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Path",
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "monetary": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }

    HELP_TEXT = (
        "Commands:\n"
        "  show                      show the current filtered table\n"
        "  segments                  list segment types with statistics\n"
        "  segment <name>            filter by segment type (e.g. segment High-Value Customer)\n"
        "  dates <start> <end>       filter by transaction date range, YYYY-MM-DD (use - to skip a side)\n"
        "  reset                     clear all filters\n"
        "  help                      show this help\n"
        "  quit                      exit"
    )

    def __init__(self):
        self.data = None
        self.view = None
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    def load_processed_data(self, df):
        """Load the output of DataProcessor.process_all()."""
        if df is None:
            raise ValueError("No processed data provided")
        missing = [c for c in self.REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError("Processed data is missing columns: {}".format(", ".join(missing)))

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        self.reset_filters()

    def _apply_filters(self):
        if self.data is None:
            self.view = None
            return self.view

        mask = pd.Series(True, index=self.data.index)
        if self.segment_filter:
            mask &= self.data["segment"].astype(str).str.lower() == self.segment_filter.lower()
        if self.start_date is not None:
            mask &= self.data["trans_date"] >= self.start_date
        if self.end_date is not None:
            mask &= self.data["trans_date"] < self.end_date + pd.Timedelta(days=1)
        self.view = self.data[mask].reset_index(drop=True)
        return self.view

    def filter_by_segment(self, segment):
        """Filter by segment type (None or empty clears the segment filter)."""
        self.segment_filter = segment if segment else None
        return self._apply_filters()

    def filter_by_date_range(self, start=None, end=None):
        """Filter by transaction date range (inclusive). Accepts YYYY-MM-DD strings or Timestamps."""
        self.start_date = self._parse_date(start)
        self.end_date = self._parse_date(end)
        if self.start_date is not None and self.end_date is not None and self.start_date > self.end_date:
            raise ValueError("Start date must not be later than end date")
        return self._apply_filters()

    def reset_filters(self):
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        return self._apply_filters()

    @staticmethod
    def _parse_date(value):
        if value is None:
            return None
        if isinstance(value, pd.Timestamp):
            return value.normalize()
        text = str(value).strip()
        if text in ("", "-"):
            return None
        try:
            return pd.to_datetime(text, format="%Y-%m-%d")
        except (ValueError, TypeError):
            raise ValueError("Invalid date '{}', expected YYYY-MM-DD".format(text))

    def segment_statistics(self, df=None):
        """Store count and transaction amount proportions for each segment type."""
        columns = ["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
        src = self.data if df is None else df
        if src is None or src.empty:
            return pd.DataFrame(columns=columns)

        total_stores = src["store_id"].nunique()
        total_amount = float(src["amount"].sum())
        stats = (
            src.groupby("segment")
            .agg(store_count=("store_id", "nunique"), amount_total=("amount", "sum"))
            .reset_index()
        )
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = stats["amount_total"] / total_amount if total_amount else 0.0
        stats = stats.sort_values("store_count", ascending=False).reset_index(drop=True)
        return stats[columns]

    def build_table(self, df=None):
        """Build the display table ordered by business group and transaction date."""
        src = self.view if df is None else df
        if src is None or src.empty:
            return pd.DataFrame(columns=[self.TABLE_HEADERS[c] for c in self.TABLE_COLUMNS])

        table = src.sort_values(["biz_id", "trans_date"], kind="mergesort")[self.TABLE_COLUMNS].copy()
        table["trans_date"] = table["trans_date"].dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].astype(float).round(2)
        return table.rename(columns=self.TABLE_HEADERS).reset_index(drop=True)

    def render_table(self, df=None):
        """Return the formatted table as text."""
        table = self.build_table(df)
        if table.empty:
            return "No records match the current filters."
        return table.to_string(index=False)

    def render_statistics(self, df=None):
        """Return formatted segment statistics as text."""
        stats = self.segment_statistics(df)
        if stats.empty:
            return "No segment statistics available."
        out = stats.copy()
        out["store_ratio"] = (out["store_ratio"] * 100).round(2).astype(str) + "%"
        out["amount_ratio"] = (out["amount_ratio"] * 100).round(2).astype(str) + "%"
        out["amount_total"] = out["amount_total"].astype(float).round(2)
        out.columns = ["Segment", "Store Count", "Store Ratio", "Amount Total", "Amount Ratio"]
        return out.to_string(index=False)

    def display(self, df=None, output=print):
        """Print the table and a short summary of active filters."""
        src = self.view if df is None else df
        count = 0 if src is None else len(src)
        filters = []
        if self.segment_filter:
            filters.append("segment={}".format(self.segment_filter))
        if self.start_date is not None:
            filters.append("start={}".format(self.start_date.strftime("%Y-%m-%d")))
        if self.end_date is not None:
            filters.append("end={}".format(self.end_date.strftime("%Y-%m-%d")))
        output("Filters: {}".format(", ".join(filters) if filters else "none"))
        output("Records: {}".format(count))
        output(self.render_table(src))

    def run_interactive(self, input_func=input, output=print):
        """Interactive query loop for filtering by segment or date range."""
        if self.data is None:
            raise RuntimeError("No processed data loaded")

        output(self.HELP_TEXT)
        self.display(output=output)

        while True:
            try:
                line = input_func("query> ").strip()
            except (EOFError, KeyboardInterrupt):
                output("")
                break
            if not line:
                continue

            parts = line.split()
            cmd = parts[0].lower()
            args = parts[1:]

            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output(self.HELP_TEXT)
                elif cmd == "show":
                    self.display(output=output)
                elif cmd == "segments":
                    output(self.render_statistics())
                elif cmd == "stats":
                    output(self.render_statistics(self.view))
                elif cmd == "segment":
                    name = " ".join(args)
                    if not name:
                        output("Usage: segment <name>")
                        continue
                    valid = set(self.data["segment"].astype(str).str.lower())
                    if name.lower() not in valid:
                        output("Unknown segment '{}'. Use 'segments' to list them.".format(name))
                        continue
                    self.filter_by_segment(name)
                    self.display(output=output)
                elif cmd == "dates":
                    if len(args) != 2:
                        output("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                        continue
                    self.filter_by_date_range(args[0], args[1])
                    self.display(output=output)
                elif cmd == "reset":
                    self.reset_filters()
                    self.display(output=output)
                else:
                    output("Unknown command '{}'. Type 'help' for usage.".format(cmd))
            except ValueError as exc:
                output("Error: {}".format(exc))
