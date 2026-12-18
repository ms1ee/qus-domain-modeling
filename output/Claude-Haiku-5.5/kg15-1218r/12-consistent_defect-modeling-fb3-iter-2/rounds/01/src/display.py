"""Command-line display of processed high-value store data with interactive queries.

The module is self-contained (it only depends on pandas) so that it can be
imported directly as the top-level module ``display``.
"""

import pandas as pd


SEGMENT_ORDER = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]


class DataDisplay:
    """Presents processed data as a table and supports interactive filtering."""

    # Raw column names of the report table (kept for programmatic access).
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

    # Human-readable headers used when printing.
    HEADERS = {
        "biz_id": "Business Group",
        "trans_date": "Transaction Date",
        "store_id": "Store ID",
        "brand_name": "Brand",
        "org_path": "Org Structure",
        "private_domain_type": "Private Domain Type",
        "segment": "RFM Segment",
        "avg_monthly_amount": "Avg Monthly Amount",
        "value_tag": "Value Tag",
        "detail_link": "Data Detail Link",
    }

    STATISTICS_COLUMNS = [
        "segment",
        "store_count",
        "store_count_proportion",
        "transaction_count",
        "amount_total",
        "amount_contribution_proportion",
    ]

    HELP_TEXT = (
        "Commands:\n"
        "  segment <name>            filter by RFM segment (e.g. High-Value Customer)\n"
        "  segment                   clear the segment filter\n"
        "  dates <start> <end>       filter by transaction date range (YYYY-MM-DD)\n"
        "  dates <start>             filter from a start date onward\n"
        "  dates                     clear the date filter\n"
        "  reset                     clear all filters\n"
        "  stats                     show segmentation statistics\n"
        "  segments                  list available segment types\n"
        "  help                      show this help\n"
        "  quit                      exit"
    )

    def __init__(self):
        self.processed_df = self._empty_processed()
        self.report_df = pd.DataFrame(columns=self.REPORT_COLUMNS)
        self.segment_filter = None
        self.start_date = None
        self.end_date = None

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def load_processed_data(self, df):
        """Load the process_all() output, print the table and start interaction."""
        self.processed_df = self._prepare(df)
        self.segment_filter = None
        self.start_date = None
        self.end_date = None
        self.report_df = self.build_report(self.processed_df)

        print("=" * 80)
        print("High-Value Store Operations Analytics")
        print("=" * 80)
        self.print_statistics()
        self._refresh()
        self._interactive_loop()

    def build_report(self, df):
        """Return the report table (one row per transaction) with REPORT_COLUMNS."""
        if df is None or df.empty:
            return pd.DataFrame(columns=self.REPORT_COLUMNS)

        report = df.copy()
        for col in self.REPORT_COLUMNS:
            if col not in report.columns:
                report[col] = ""
        report = report.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)
        report["trans_date"] = pd.to_datetime(report["trans_date"]).dt.strftime("%Y-%m-%d")
        return report[self.REPORT_COLUMNS]

    def filter_report(self, segment=None, start_date=None, end_date=None):
        """Return the report table filtered by segment and/or inclusive date range."""
        data = self.processed_df
        if data.empty:
            return self.build_report(data)

        mask = pd.Series(True, index=data.index)
        if segment:
            wanted = str(segment).strip().lower()
            mask &= data["segment"].astype(str).str.lower() == wanted
        if start_date is not None:
            mask &= data["trans_date"] >= pd.Timestamp(start_date)
        if end_date is not None:
            # end date is inclusive of the whole day
            mask &= data["trans_date"] < pd.Timestamp(end_date) + pd.Timedelta(days=1)
        return self.build_report(data[mask])

    def segment_statistics(self, df=None):
        """Store count proportion and transaction amount contribution per segment.

        Proportions are fractions in [0, 1].
        """
        data = self.processed_df if df is None else self._prepare(df)
        rows = []
        if data.empty:
            total_stores = 0
            total_amount = 0.0
            total_txn = 0
        else:
            total_stores = data["store_id"].nunique()
            total_amount = float(data["amount"].sum())
            total_txn = len(data)

        for seg in SEGMENT_ORDER:
            sub = data[data["segment"] == seg] if not data.empty else data
            stores = int(sub["store_id"].nunique()) if not sub.empty else 0
            txn = int(len(sub))
            amount = float(sub["amount"].sum()) if not sub.empty else 0.0
            rows.append(
                {
                    "segment": seg,
                    "store_count": stores,
                    "store_count_proportion": (stores / total_stores) if total_stores else 0.0,
                    "transaction_count": txn,
                    "amount_total": round(amount, 2),
                    "amount_contribution_proportion": (amount / total_amount) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=self.STATISTICS_COLUMNS)

    def print_statistics(self):
        stats = self.segment_statistics()
        printable = stats.copy()
        printable["store_count_proportion"] = (printable["store_count_proportion"] * 100).round(2)
        printable["amount_contribution_proportion"] = (
            printable["amount_contribution_proportion"] * 100
        ).round(2)
        printable = printable.rename(
            columns={
                "segment": "Segment",
                "store_count": "Store Count",
                "store_count_proportion": "Store Share (%)",
                "transaction_count": "Transactions",
                "amount_total": "Amount Total",
                "amount_contribution_proportion": "Amount Share (%)",
            }
        )
        print("Segmentation Statistics")
        print(printable.to_string(index=False))
        print()

    def print_table(self, report):
        print(f"Rows: {len(report)}")
        if report.empty:
            print("(no matching records)")
        else:
            printable = report.rename(columns=self.HEADERS)
            print(printable.to_string(index=False))
        print()

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    @staticmethod
    def _empty_processed():
        return pd.DataFrame(
            columns=[
                "biz_id",
                "trans_date",
                "store_id",
                "brand_name",
                "org_path",
                "private_domain_type",
                "amount",
                "segment",
                "value_tag",
                "detail_link",
                "monetary",
                "avg_monthly_amount",
            ]
        )

    def _prepare(self, df):
        if df is None or len(df) == 0:
            return self._empty_processed()
        data = df.copy().reset_index(drop=True)
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        if "amount" in data.columns:
            data["amount"] = pd.to_numeric(data["amount"], errors="coerce").fillna(0.0)
        if "monetary" in data.columns:
            data["avg_monthly_amount"] = pd.to_numeric(data["monetary"], errors="coerce").round(2)
        elif "avg_monthly_amount" not in data.columns:
            data["avg_monthly_amount"] = 0.0
        for col in self.REPORT_COLUMNS:
            if col not in data.columns:
                data[col] = ""
        return data

    def _refresh(self):
        filtered = self.filter_report(self.segment_filter, self.start_date, self.end_date)
        active = []
        active.append(f"segment={self.segment_filter or 'ALL'}")
        if self.start_date is not None or self.end_date is not None:
            s = self.start_date.strftime("%Y-%m-%d") if self.start_date is not None else "-inf"
            e = self.end_date.strftime("%Y-%m-%d") if self.end_date is not None else "+inf"
            active.append(f"dates={s}..{e}")
        else:
            active.append("dates=ALL")
        print("Active filters: " + ", ".join(active))
        self.print_table(filtered)
        self.report_df = filtered

    def _interactive_loop(self):
        print(self.HELP_TEXT)
        while True:
            try:
                raw = input("query> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break

            command, _, arg = raw.strip().partition(" ")
            command = command.lower()
            arg = arg.strip()

            if not command:
                continue
            if command in ("quit", "exit", "q"):
                break
            if command == "help":
                print(self.HELP_TEXT)
                continue
            if command == "segments":
                for seg in SEGMENT_ORDER:
                    print(f"  - {seg}")
                continue
            if command == "stats":
                self.print_statistics()
                continue
            if command == "reset":
                self.segment_filter = None
                self.start_date = None
                self.end_date = None
            elif command == "segment":
                self._set_segment(arg)
            elif command == "dates":
                if not self._set_dates(arg):
                    continue
            else:
                print(f"Unknown command: {command}. Type 'help' for options.")
                continue
            self._refresh()

    def _set_segment(self, name):
        if not name:
            self.segment_filter = None
            return
        for seg in SEGMENT_ORDER:
            if seg.lower() == name.lower():
                self.segment_filter = seg
                return
        print(f"Unknown segment '{name}'. Available segments:")
        for seg in SEGMENT_ORDER:
            print(f"  - {seg}")

    def _set_dates(self, arg):
        parts = arg.split()
        if not parts:
            self.start_date = None
            self.end_date = None
            return True
        if len(parts) > 2:
            print("Usage: dates <start YYYY-MM-DD> [end YYYY-MM-DD]")
            return False
        try:
            start = pd.Timestamp(parts[0])
            end = pd.Timestamp(parts[1]) if len(parts) == 2 else None
        except (ValueError, TypeError):
            print("Invalid date format. Use YYYY-MM-DD.")
            return False
        if end is not None and end < start:
            print("End date must not be earlier than start date.")
            return False
        self.start_date = start
        self.end_date = end
        return True
