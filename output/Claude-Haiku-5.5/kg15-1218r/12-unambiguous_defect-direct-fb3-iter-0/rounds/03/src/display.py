"""Command-line table display, filtering and interactive query of processed store data."""

import pandas as pd

from data_processor import SEGMENT_NAMES

REQUIRED_DISPLAY_COLUMNS = [
    "biz_id", "trans_date", "store_id", "brand_name", "org_path",
    "private_domain_type", "segment", "monetary", "value_tag", "detail_link",
]

HELP_TEXT = """Commands:
  help                       show this help
  segments                   list segment types
  segment <name>|all         filter by RFM segment type (e.g. segment High-Value Customer)
  dates <start> <end>|all    filter by transaction date range, YYYY-MM-DD (inclusive)
  show                       show the table with current filters
  stats                      show store-count and amount proportions per segment
  reset                      clear all filters
  quit                       exit"""


class DataDisplay:
    """Holds processed data, applies filters and renders tables."""

    def __init__(self):
        self._data = pd.DataFrame(columns=REQUIRED_DISPLAY_COLUMNS)
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        missing = [c for c in REQUIRED_DISPLAY_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        self.reset_filters()

    # -------------------------------------------------------------- filters
    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    def filter_by_segment(self, segment):
        """Filter by segment type (case-insensitive). None or 'all' clears the filter."""
        if segment is None or str(segment).strip().lower() in ("", "all"):
            self._segment = None
            return self.get_filtered()
        matched = None
        for name in SEGMENT_NAMES:
            if name.lower() == str(segment).strip().lower():
                matched = name
                break
        if matched is None:
            raise ValueError(f"Unknown segment '{segment}'. Known segments: {', '.join(SEGMENT_NAMES)}")
        self._segment = matched
        return self.get_filtered()

    def filter_by_date_range(self, start=None, end=None):
        """Filter by inclusive date range (YYYY-MM-DD). None clears that bound."""
        try:
            s = pd.to_datetime(start, format="%Y-%m-%d") if start else None
            e = pd.to_datetime(end, format="%Y-%m-%d") if end else None
        except (ValueError, TypeError) as exc:
            raise ValueError("Dates must use the YYYY-MM-DD format") from exc
        if s is not None and e is not None and s > e:
            raise ValueError("Start date must not be later than end date")
        self._start, self._end = s, e
        return self.get_filtered()

    def get_filtered(self):
        df = self._data
        if self._segment is not None:
            df = df[df["segment"] == self._segment]
        if self._start is not None:
            df = df[df["trans_date"] >= self._start]
        if self._end is not None:
            df = df[df["trans_date"] < self._end + pd.Timedelta(days=1)]
        return df.reset_index(drop=True)

    def _filter_description(self):
        seg = self._segment if self._segment else "all"
        s = self._start.strftime("%Y-%m-%d") if self._start is not None else "any"
        e = self._end.strftime("%Y-%m-%d") if self._end is not None else "any"
        return f"segment={seg} | dates={s}..{e}"

    # ------------------------------------------------------------ rendering
    def render_table(self, df=None):
        df = self.get_filtered() if df is None else df
        if df.empty:
            return "No records match the current filters."
        view = pd.DataFrame({
            "Business Group": df["biz_id"].astype(str),
            "Transaction Date": pd.to_datetime(df["trans_date"]).dt.strftime("%Y-%m-%d"),
            "Store ID": df["store_id"].astype(str),
            "Brand": df["brand_name"].astype(str),
            "Org Path": df["org_path"].astype(str),
            "Private Domain": df["private_domain_type"].astype(str),
            "RFM Segment": df["segment"].astype(str),
            "Avg Monthly Amount": df["monetary"].map(lambda v: f"{float(v):,.2f}"),
            "Value Tag": df["value_tag"].astype(str),
            "Data Detail Link": df["detail_link"].astype(str),
        })
        return view.to_string(index=False)

    def render_segment_statistics(self):
        data = self._data
        if data.empty:
            return "No data loaded."
        per = data.groupby("segment").agg(
            store_count=("store_id", "nunique"),
            amount_total=("amount", "sum"),
        ).reindex(SEGMENT_NAMES, fill_value=0)
        total_stores = per["store_count"].sum()
        total_amount = per["amount_total"].sum()
        per["Store Share"] = (per["store_count"] / total_stores * 100).round(2).astype(str) + "%" if total_stores else "0%"
        per["Amount Share"] = (per["amount_total"] / total_amount * 100).round(2).astype(str) + "%" if total_amount else "0%"
        out = per.reset_index().rename(columns={
            "segment": "Segment", "store_count": "Stores", "amount_total": "Total Amount",
        })
        out["Total Amount"] = out["Total Amount"].map(lambda v: f"{float(v):,.2f}")
        return out[["Segment", "Stores", "Store Share", "Total Amount", "Amount Share"]].to_string(index=False)

    def show(self):
        print(f"Filters: {self._filter_description()}")
        print(self.render_table())

    # ---------------------------------------------------------- interaction
    def run_interactive(self, input_func=input, output_func=print):
        output_func(HELP_TEXT)
        self.show()
        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break
            parts = raw.strip().split()
            if not parts:
                continue
            cmd, args = parts[0].lower(), parts[1:]
            try:
                if cmd in ("quit", "exit", "q"):
                    break
                elif cmd == "help":
                    output_func(HELP_TEXT)
                elif cmd == "segments":
                    output_func("\n".join(SEGMENT_NAMES))
                elif cmd == "segment":
                    if not args:
                        raise ValueError("Usage: segment <name>|all")
                    self.filter_by_segment(" ".join(args))
                    self.show_with(output_func)
                elif cmd == "dates":
                    if len(args) == 1 and args[0].lower() == "all":
                        self.filter_by_date_range(None, None)
                    elif len(args) == 2:
                        self.filter_by_date_range(args[0], args[1])
                    else:
                        raise ValueError("Usage: dates <start> <end>  or  dates all")
                    self.show_with(output_func)
                elif cmd == "show":
                    self.show_with(output_func)
                elif cmd == "stats":
                    output_func(self.render_segment_statistics())
                elif cmd == "reset":
                    self.reset_filters()
                    self.show_with(output_func)
                else:
                    output_func(f"Unknown command '{cmd}'. Type 'help' for usage.")
            except ValueError as exc:
                output_func(f"Error: {exc}")

    def show_with(self, output_func):
        output_func(f"Filters: {self._filter_description()}")
        output_func(self.render_table())
