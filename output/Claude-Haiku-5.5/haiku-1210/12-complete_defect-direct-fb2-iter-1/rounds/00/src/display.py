"""Command-line display, segment statistics and interactive filtering."""

import pandas as pd

from data_processor import SEGMENT_NAMES

MENU_TEXT = """Commands:
  1  show all records (clear filters)
  2  filter by segment type (name or number)
  3  filter by date range (YYYY-MM-DD YYYY-MM-DD)
  4  show segment statistics
  q  quit"""


class DataDisplay:
    """Presents processed high-value store data as tables with interactive filters."""

    COLUMN_LABELS = {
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
    DATE_FORMAT = "%Y-%m-%d"

    def __init__(self, output_func=None, input_func=None):
        self._out = output_func or print
        self._in = input_func or input
        self._data = pd.DataFrame()
        self._segment = None
        self._start = None
        self._end = None

    # --------------------------------------------------------------- loading
    def load_processed_data(self, df):
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data.reset_index(drop=True)
        self.reset_filters()

    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    # ------------------------------------------------------------- filtering
    def available_segments(self):
        if self._data.empty or "segment" not in self._data.columns:
            return []
        present = set(self._data["segment"].dropna().unique())
        return [s for s in SEGMENT_NAMES if s in present]

    def _resolve_segment(self, value):
        text = str(value).strip()
        if text.isdigit():
            i = int(text) - 1
            if 0 <= i < len(SEGMENT_NAMES):
                return SEGMENT_NAMES[i]
            return None
        for name in SEGMENT_NAMES:
            if name.lower() == text.lower():
                return name
        return None

    def filter_by_segment(self, segment):
        if segment is None or str(segment).strip() == "":
            self._segment = None
            return self.current_view()
        name = self._resolve_segment(segment)
        if name is None:
            raise ValueError(f"Unknown segment type: {segment}")
        self._segment = name
        return self.current_view()

    def filter_by_date_range(self, start=None, end=None):
        start_ts = pd.Timestamp(start).normalize() if start not in (None, "") else None
        end_ts = pd.Timestamp(end).normalize() if end not in (None, "") else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise ValueError("Start date must not be later than end date")
        self._start = start_ts
        self._end = end_ts
        return self.current_view()

    def current_view(self):
        df = self._data
        if df.empty:
            return df
        if self._segment is not None and "segment" in df.columns:
            df = df[df["segment"] == self._segment]
        if self._start is not None:
            df = df[df["trans_date"] >= self._start]
        if self._end is not None:
            df = df[df["trans_date"] < self._end + pd.Timedelta(days=1)]
        return df

    # ------------------------------------------------------------ rendering
    def build_table(self, df=None):
        src = self.current_view() if df is None else df
        cols = [c for c in self.COLUMN_LABELS if c in src.columns]
        table = src[cols].copy()
        sort_cols = [c for c in ["biz_id", "trans_date", "store_id"] if c in table.columns]
        if sort_cols:
            table = table.sort_values(sort_cols, kind="mergesort")
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime(self.DATE_FORMAT)
        if "monetary" in table.columns:
            table["monetary"] = table["monetary"].astype(float).round(2)
        ordered = [c for c in self.COLUMN_LABELS if c in table.columns]
        return table[ordered].rename(columns=self.COLUMN_LABELS).reset_index(drop=True)

    def render(self, df=None):
        src = self.current_view() if df is None else df
        if src.empty:
            return "No records match the current filters."
        header = (
            f"Showing {len(src)} record(s)"
            f" | segment: {self._segment or 'All'}"
            f" | date range: "
            f"{self._start.strftime(self.DATE_FORMAT) if self._start is not None else 'any'}"
            f" to {self._end.strftime(self.DATE_FORMAT) if self._end is not None else 'any'}"
        )
        table = self.build_table(src)
        return header + "\n" + table.to_string(index=False)

    def show(self):
        self._out(self.render())

    # ------------------------------------------------------------ statistics
    def segment_statistics(self):
        columns = [
            "Segment",
            "Store Count",
            "Store Share (%)",
            "Transaction Amount",
            "Amount Share (%)",
        ]
        if self._data.empty or "segment" not in self._data.columns:
            return pd.DataFrame(columns=columns)
        total_stores = self._data["store_id"].nunique()
        total_amount = float(self._data["amount"].sum())
        rows = []
        for seg in SEGMENT_NAMES:
            sub = self._data[self._data["segment"] == seg]
            stores = int(sub["store_id"].nunique())
            amount = float(sub["amount"].sum())
            rows.append(
                {
                    "Segment": seg,
                    "Store Count": stores,
                    "Store Share (%)": round(100.0 * stores / total_stores, 2) if total_stores else 0.0,
                    "Transaction Amount": round(amount, 2),
                    "Amount Share (%)": round(100.0 * amount / total_amount, 2) if total_amount else 0.0,
                }
            )
        return pd.DataFrame(rows, columns=columns)

    def show_segment_statistics(self):
        self._out(self.segment_statistics().to_string(index=False))

    # ----------------------------------------------------------- interaction
    def run_interactive(self):
        if self._data.empty:
            self._out("No processed data to display.")
            return
        while True:
            self.show()
            self._out("")
            self._out(MENU_TEXT)
            try:
                choice = self._in("Select an option: ").strip().lower()
            except EOFError:
                break
            try:
                if choice in ("q", "quit", "exit"):
                    break
                elif choice == "1":
                    self.reset_filters()
                elif choice == "2":
                    self._out("Segment types:")
                    for i, seg in enumerate(self.available_segments() or SEGMENT_NAMES, 1):
                        self._out(f"  {i}. {seg}")
                    value = self._in("Enter segment name or number (blank = all): ")
                    self.filter_by_segment(value)
                elif choice == "3":
                    start = self._in("Start date (YYYY-MM-DD, blank = none): ").strip()
                    end = self._in("End date (YYYY-MM-DD, blank = none): ").strip()
                    self.filter_by_date_range(start or None, end or None)
                elif choice == "4":
                    self.show_segment_statistics()
                    self._in("Press Enter to continue...")
                else:
                    self._out("Unknown option, please try again.")
            except (ValueError, TypeError) as exc:
                self._out(f"Error: {exc}")
            except EOFError:
                break
        self._out("Exited.")
