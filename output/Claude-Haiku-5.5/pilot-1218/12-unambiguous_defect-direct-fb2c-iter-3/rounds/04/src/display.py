"""Command-line display, segment statistics, and interactive querying."""

import pandas as pd

DISPLAY_COLUMNS = [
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
DISPLAY_LABELS = {
    "segment": "rfm_segment",
    "monetary": "avg_monthly_amount",
}


class DataDisplay:
    """Presents processed analytics data in tables and supports interactive queries."""

    def __init__(self):
        self.data = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("No processed data provided")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self.data = data.reset_index(drop=True)

    def _require_data(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded; call load_processed_data() first")

    def format_table(self, df):
        """Rows ordered by biz_id and trans_date, with the detail link as the last column."""
        cols = [c for c in DISPLAY_COLUMNS if c in df.columns]
        if df.empty:
            return pd.DataFrame(columns=[DISPLAY_LABELS.get(c, c) for c in cols])
        out = df.sort_values(["biz_id", "trans_date"], kind="mergesort").copy()
        out["trans_date"] = out["trans_date"].dt.strftime("%Y-%m-%d")
        if "monetary" in out.columns:
            out["monetary"] = out["monetary"].round(2)
        out = out[cols].rename(columns=DISPLAY_LABELS)
        return out.reset_index(drop=True)

    def show_table(self, df=None):
        self._require_data()
        target = self.data if df is None else df
        table = self.format_table(target)
        if table.empty:
            print("No records match the current query.")
            return
        print(table.to_string(index=False))
        print(f"\nRows: {len(table)}")

    def filter_by_segment(self, segment, df=None):
        self._require_data()
        target = self.data if df is None else df
        return target[target["segment"].astype(str).str.lower() == str(segment).lower()]

    def filter_by_date_range(self, start=None, end=None, df=None):
        self._require_data()
        target = self.data if df is None else df
        mask = pd.Series(True, index=target.index)
        if start is not None:
            mask &= target["trans_date"] >= pd.Timestamp(start)
        if end is not None:
            mask &= target["trans_date"] <= pd.Timestamp(end)
        return target[mask]

    def segment_statistics(self, df=None):
        """Store count proportion and transaction amount contribution per segment."""
        self._require_data()
        target = self.data if df is None else df
        cols = ["segment", "store_count", "store_pct", "amount", "amount_pct"]
        if target.empty:
            return pd.DataFrame(columns=cols)
        total_stores = target["store_id"].nunique()
        total_amount = float(target["amount"].sum())
        rows = []
        for seg, g in target.groupby("segment"):
            stores = g["store_id"].nunique()
            amt = float(g["amount"].sum())
            rows.append(
                {
                    "segment": seg,
                    "store_count": stores,
                    "store_pct": round(100.0 * stores / total_stores, 2) if total_stores else 0.0,
                    "amount": round(amt, 2),
                    "amount_pct": round(100.0 * amt / total_amount, 2) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=cols).sort_values("store_count", ascending=False).reset_index(drop=True)

    def show_segment_statistics(self, df=None):
        stats = self.segment_statistics(df)
        if stats.empty:
            print("No segment statistics available.")
            return
        print(stats.to_string(index=False))

    def _print_menu(self):
        print("\n=== High-Value Store Operations Analytics ===")
        print("1. Show all records")
        print("2. Show segment statistics")
        print("3. Filter by RFM segment")
        print("4. Filter by transaction date range")
        print("5. Exit")

    @staticmethod
    def _parse_date(text):
        text = text.strip()
        if not text:
            return None
        return pd.to_datetime(text, format="%Y-%m-%d")

    def run_interactive(self):
        self._require_data()
        segments = sorted(self.data["segment"].dropna().unique().tolist())
        current = self.data
        try:
            while True:
                self._print_menu()
                choice = input("Select option: ").strip()
                if choice == "1":
                    current = self.data
                    self.show_table(current)
                elif choice == "2":
                    self.show_segment_statistics(self.data)
                elif choice == "3":
                    print("Available segments:")
                    for idx, seg in enumerate(segments, 1):
                        print(f"  {idx}. {seg}")
                    sel = input("Enter segment number or name: ").strip()
                    if sel.isdigit() and 1 <= int(sel) <= len(segments):
                        seg_name = segments[int(sel) - 1]
                    else:
                        seg_name = sel
                    current = self.filter_by_segment(seg_name, self.data)
                    print(f"Filter: segment = {seg_name}")
                    self.show_table(current)
                elif choice == "4":
                    try:
                        start = self._parse_date(input("Start date (YYYY-MM-DD, blank for none): "))
                        end = self._parse_date(input("End date (YYYY-MM-DD, blank for none): "))
                    except ValueError:
                        print("Invalid date format. Use YYYY-MM-DD.")
                        continue
                    current = self.filter_by_date_range(start, end, self.data)
                    print(f"Filter: date range {start} to {end}")
                    self.show_table(current)
                elif choice == "5":
                    print("Exiting.")
                    break
                else:
                    print("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
