"""Command-line tabular display and interactive query of processed store data."""

import pandas as pd

REQUIRED_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "amount",
    "segment",
    "monetary",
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
    "rfm_segment",
    "avg_monthly_amount",
    "value_tag",
    "Data Detail Link",
]


class DataDisplay:
    """Builds report rows, supports filtering and renders them as text tables."""

    def __init__(self):
        self._data = None
        self._report = None

    def load_processed_data(self, df):
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")

        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data

        report = data[
            [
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
        ].rename(
            columns={
                "segment": "rfm_segment",
                "monetary": "avg_monthly_amount",
                "detail_link": "Data Detail Link",
            }
        )
        self._report = report.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        ).reset_index(drop=True)[REPORT_COLUMNS]

    def _ensure_loaded(self):
        if self._report is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    def get_report(self, segment=None, start_date=None, end_date=None):
        """Return report rows filtered by RFM segment type and/or date range."""
        self._ensure_loaded()
        rep = self._report
        if segment:
            rep = rep[rep["rfm_segment"] == segment]
        if start_date is not None and str(start_date).strip() != "":
            rep = rep[rep["trans_date"] >= pd.to_datetime(start_date)]
        if end_date is not None and str(end_date).strip() != "":
            rep = rep[rep["trans_date"] <= pd.to_datetime(end_date)]
        return rep.reset_index(drop=True)

    def segment_statistics(self):
        """Store count and transaction amount contribution proportions per segment."""
        self._ensure_loaded()
        stores = (
            self._data.groupby("store_id")
            .agg(segment=("segment", "first"), amount=("amount", "sum"))
            .reset_index()
        )
        total_stores = len(stores)
        total_amount = float(stores["amount"].sum())
        if total_stores == 0:
            return pd.DataFrame(
                columns=[
                    "segment",
                    "store_count",
                    "store_count_proportion",
                    "amount",
                    "amount_contribution_proportion",
                ]
            )

        stats = (
            stores.groupby("segment")
            .agg(store_count=("store_id", "count"), amount=("amount", "sum"))
            .reset_index()
        )
        stats["store_count_proportion"] = stats["store_count"] / total_stores
        stats["amount_contribution_proportion"] = (
            stats["amount"] / total_amount if total_amount > 0 else 0.0
        )
        stats["store_count_proportion"] = stats["store_count_proportion"].round(4)
        stats["amount_contribution_proportion"] = stats["amount_contribution_proportion"].round(4)
        stats["amount"] = stats["amount"].round(2)
        return stats.sort_values("store_count", ascending=False).reset_index(drop=True)

    def render_table(self, df):
        """Render a report DataFrame as a plain-text table."""
        if df.empty:
            return "No records match the current filters."
        view = df.copy()
        view["trans_date"] = pd.to_datetime(view["trans_date"]).dt.strftime("%Y-%m-%d")
        return view.to_string(
            index=False,
            float_format=lambda x: f"{x:,.2f}",
            max_colwidth=None,
        )

    @staticmethod
    def _print_help(output):
        output("\nOptions:")
        output("  1  Show table (with current filters)")
        output("  2  Filter by RFM segment type")
        output("  3  Filter by date range (YYYY-MM-DD)")
        output("  4  Show segment statistics")
        output("  5  Clear all filters")
        output("  0  Quit")

    def run_interactive(self, input_func=input, output_func=print):
        """Interactive query loop with live-updated filtered tables."""
        self._ensure_loaded()
        segment = None
        start = None
        end = None
        self._print_help(output_func)

        def current_filter_text():
            parts = []
            parts.append(f"segment={segment or 'ALL'}")
            parts.append(f"start={start or 'OPEN'}")
            parts.append(f"end={end or 'OPEN'}")
            return ", ".join(parts)

        while True:
            try:
                choice = str(input_func("\nSelect option: ")).strip()
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            if choice == "1":
                filtered = self.get_report(segment=segment, start_date=start, end_date=end)
                output_func(f"\nFilters: {current_filter_text()} | rows: {len(filtered)}")
                output_func(self.render_table(filtered))

            elif choice == "2":
                segments = sorted(self._report["rfm_segment"].unique())
                output_func("\nAvailable segment types:")
                for idx, name in enumerate(segments, start=1):
                    output_func(f"  {idx}. {name}")
                try:
                    entry = str(input_func("Enter segment name or number (blank = all): ")).strip()
                except (EOFError, KeyboardInterrupt):
                    break
                if entry == "":
                    segment = None
                elif entry.isdigit() and 1 <= int(entry) <= len(segments):
                    segment = segments[int(entry) - 1]
                elif entry in segments:
                    segment = entry
                else:
                    output_func("Unknown segment type; filter unchanged.")
                    continue
                filtered = self.get_report(segment=segment, start_date=start, end_date=end)
                output_func(f"\nFilters: {current_filter_text()} | rows: {len(filtered)}")
                output_func(self.render_table(filtered))

            elif choice == "3":
                try:
                    s_in = str(input_func("Start date YYYY-MM-DD (blank = open): ")).strip()
                    e_in = str(input_func("End date YYYY-MM-DD (blank = open): ")).strip()
                except (EOFError, KeyboardInterrupt):
                    break
                try:
                    if s_in:
                        pd.to_datetime(s_in)
                    if e_in:
                        pd.to_datetime(e_in)
                except (ValueError, TypeError):
                    output_func("Invalid date format; filter unchanged.")
                    continue
                start = s_in or None
                end = e_in or None
                filtered = self.get_report(segment=segment, start_date=start, end_date=end)
                output_func(f"\nFilters: {current_filter_text()} | rows: {len(filtered)}")
                output_func(self.render_table(filtered))

            elif choice == "4":
                stats = self.segment_statistics()
                if stats.empty:
                    output_func("No segment statistics available.")
                else:
                    output_func(stats.to_string(index=False, float_format=lambda x: f"{x:,.4f}"))

            elif choice == "5":
                segment = None
                start = None
                end = None
                filtered = self.get_report()
                output_func(f"\nFilters cleared | rows: {len(filtered)}")
                output_func(self.render_table(filtered))

            elif choice in ("0", "q", "Q", "quit", "exit"):
                break

            else:
                output_func("Unrecognized option.")
                self._print_help(output_func)
