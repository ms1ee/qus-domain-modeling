"""Command-line tabular display, drill-down links, filtering and statistics."""

import pandas as pd


class DataDisplay:
    """Presents processed store-transaction data in a table and supports interactive queries."""

    HEADERS = [
        "Business Group", "Trans Date", "Store ID", "Brand", "Org Path",
        "Private Domain", "RFM Segment", "Avg Monthly Amount", "Value Tag",
        "Access Link", "Data Detail Link",
    ]

    MENU = (
        "\n=== High-Value Store Operations Analytics ===\n"
        "1. Show all records\n"
        "2. Filter by RFM segment\n"
        "3. Filter by date range (YYYY-MM-DD)\n"
        "4. Show segment statistics\n"
        "5. Reset filters\n"
        "0. Exit\n"
    )

    def __init__(self):
        self.df = pd.DataFrame()
        self.filtered_df = pd.DataFrame()

    def load_processed_data(self, df):
        data = df.copy() if df is not None else pd.DataFrame()
        if not data.empty:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
            if "detail_link" not in data.columns:
                date_str = data["trans_date"].dt.strftime("%Y-%m-%d")
                data["detail_link"] = (
                    "repo://" + data["git_repo"].astype(str)
                    + "/detail?store_id=" + data["store_id"].astype(str)
                    + "&date=" + date_str
                )
            date_str = data["trans_date"].dt.strftime("%Y-%m-%d")
            data["access_link"] = (
                "repo://" + data["git_repo"].astype(str)
                + "/" + data["store_id"].astype(str)
                + "?date=" + date_str
            )
        self.df = data
        self.filtered_df = data.copy()

    def filter_by_segment(self, segment):
        if self.df.empty:
            self.filtered_df = self.df.copy()
            return self.filtered_df.copy()
        target = str(segment).strip().lower()
        mask = self.df["segment"].astype(str).str.strip().str.lower() == target
        self.filtered_df = self.df[mask].copy()
        return self.filtered_df.copy()

    def filter_by_date_range(self, start=None, end=None):
        if self.df.empty:
            self.filtered_df = self.df.copy()
            return self.filtered_df.copy()
        mask = pd.Series(True, index=self.df.index)
        if start:
            mask &= self.df["trans_date"] >= pd.to_datetime(start)
        if end:
            mask &= self.df["trans_date"] <= pd.to_datetime(end)
        self.filtered_df = self.df[mask].copy()
        return self.filtered_df.copy()

    def reset_filter(self):
        self.filtered_df = self.df.copy()
        return self.filtered_df.copy()

    def segment_statistics(self, df=None):
        """Store count proportion and transaction amount contribution per segment."""
        data = self.df if df is None else df
        columns = ["segment", "store_count", "store_ratio_pct", "amount_total", "amount_ratio_pct"]
        if data is None or data.empty:
            return pd.DataFrame(columns=columns)
        total_stores = data["store_id"].nunique()
        total_amount = float(data["amount"].sum())
        stats = data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reset_index()
        stats["store_ratio_pct"] = (stats["store_count"] / total_stores * 100.0) if total_stores else 0.0
        stats["amount_ratio_pct"] = (
            stats["amount_total"] / total_amount * 100.0 if total_amount else 0.0
        )
        return stats[columns].sort_values("store_count", ascending=False).reset_index(drop=True)

    @staticmethod
    def _fmt(value, digits=2):
        try:
            if pd.isna(value):
                return "N/A"
        except (TypeError, ValueError):
            pass
        if isinstance(value, float):
            return f"{value:,.{digits}f}"
        return str(value)

    def format_table(self, df=None):
        data = self.filtered_df if df is None else df
        if data is None or data.empty:
            return "No records to display."
        data = data.sort_values(["biz_id", "trans_date", "store_id"])
        rows = []
        for _, r in data.iterrows():
            date_str = pd.Timestamp(r["trans_date"]).strftime("%Y-%m-%d")
            rows.append([
                str(r["biz_id"]),
                date_str,
                str(r["store_id"]),
                str(r["brand_name"]),
                str(r["org_path"]),
                str(r["private_domain_type"]),
                str(r["segment"]),
                self._fmt(r["monetary"]),
                str(r["value_tag"]),
                str(r["access_link"]),
                str(r["detail_link"]),
            ])
        return self._render(self.HEADERS, rows)

    @staticmethod
    def _render(headers, rows):
        widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))
        line = " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
        sep = "-+-".join("-" * widths[i] for i in range(len(headers)))
        body = [" | ".join(c.ljust(widths[i]) for i, c in enumerate(row)) for row in rows]
        return "\n".join([line, sep] + body)

    def format_statistics(self, stats_df):
        if stats_df is None or stats_df.empty:
            return "No segment statistics available."
        headers = ["Segment", "Store Count", "Store Ratio %", "Amount Total", "Amount Ratio %"]
        rows = [
            [
                str(r["segment"]),
                str(int(r["store_count"])),
                f"{r['store_ratio_pct']:.2f}",
                f"{r['amount_total']:,.2f}",
                f"{r['amount_ratio_pct']:.2f}",
            ]
            for _, r in stats_df.iterrows()
        ]
        return self._render(headers, rows)

    def run_interactive(self):
        """Interactive command-line loop with real-time filtered table output."""
        if self.df.empty:
            print("No processed data available.")
            return
        while True:
            print(self.MENU)
            choice = self._ask("Select option: ")
            if choice == "1":
                self.reset_filter()
                print(self.format_table())
            elif choice == "2":
                segments = sorted(self.df["segment"].dropna().unique().tolist())
                print("Available segments:")
                for s in segments:
                    print(f"  - {s}")
                seg = self._ask("Enter segment name: ")
                self.filter_by_segment(seg)
                print(self.format_table())
            elif choice == "3":
                start = self._ask("Start date (YYYY-MM-DD, blank for none): ")
                end = self._ask("End date (YYYY-MM-DD, blank for none): ")
                try:
                    self.filter_by_date_range(start or None, end or None)
                    print(self.format_table())
                except (ValueError, TypeError) as exc:
                    print(f"Invalid date: {exc}")
            elif choice == "4":
                print(self.format_statistics(self.segment_statistics()))
            elif choice == "5":
                self.reset_filter()
                print("Filters reset.")
            elif choice == "0":
                print("Exiting.")
                break
            else:
                print("Unknown option, please try again.")

    @staticmethod
    def _ask(prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            return "0"
