"""Command-line tabular display and interactive filtering of processed results."""

from datetime import datetime

import pandas as pd

from data_processor import SEGMENT_NAMES

REQUIRED_COLUMNS = [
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

DISPLAY_HEADERS = {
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

HELP_TEXT = """Commands:
  help                      show this help
  segments                  list available segment types
  segment <name>            filter by segment type (use 'segment all' to clear)
  dates <start> <end>       filter by transaction date range, YYYY-MM-DD
                            (use 'dates all' to clear)
  reset                     clear all filters
  show                      show the current filtered table
  quit | exit               leave the interactive mode"""


def _parse_date(text):
    return pd.Timestamp(datetime.strptime(text.strip(), "%Y-%m-%d"))


class DataDisplay:
    """Holds processed transactions and renders them as filtered tables."""

    def __init__(self):
        self._data = pd.DataFrame(columns=REQUIRED_COLUMNS)
        self._segment = None
        self._start = None
        self._end = None

    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"])
        self._data = data.reset_index(drop=True)
        self.reset_filters()

    def reset_filters(self):
        self._segment = None
        self._start = None
        self._end = None

    def set_segment_filter(self, segment=None):
        if segment is None or str(segment).strip().lower() in ("", "all"):
            self._segment = None
        else:
            self._segment = str(segment).strip()

    def set_date_filter(self, start=None, end=None):
        self._start = _parse_date(start) if start else None
        self._end = _parse_date(end) if end else None
        if self._start is not None and self._end is not None and self._start > self._end:
            raise ValueError("start date is after end date")

    def filtered_data(self):
        df = self._data
        if self._segment is not None:
            df = df[df["segment"] == self._segment]
        if self._start is not None:
            df = df[df["trans_date"] >= self._start]
        if self._end is not None:
            df = df[df["trans_date"] <= self._end]
        return df

    def available_segments(self):
        present = set(self._data["segment"].dropna().unique()) if not self._data.empty else set()
        ordered = [s for s in SEGMENT_NAMES if s in present]
        return ordered + sorted(s for s in present if s not in SEGMENT_NAMES)

    def build_table(self, df=None):
        source = self.filtered_data() if df is None else df
        if source.empty:
            return pd.DataFrame(columns=[DISPLAY_HEADERS[c] for c in DISPLAY_COLUMNS])
        table = source.sort_values(
            ["biz_id", "trans_date", "store_id"], kind="mergesort"
        )[DISPLAY_COLUMNS].copy()
        table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        table["monetary"] = table["monetary"].round(2)
        table = table.rename(columns=DISPLAY_HEADERS)
        return table.reset_index(drop=True)

    def render_table(self, df=None):
        table = self.build_table(df)
        if table.empty:
            return "No matching records."
        return table.to_string(index=False)

    def run_interactive(self, input_func=input, output_func=print):
        output_func("Interactive mode. Type 'help' for commands.")
        output_func(self.render_table())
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
            parts = line.split()
            cmd = parts[0].lower()
            try:
                if cmd in ("quit", "exit"):
                    break
                elif cmd == "help":
                    output_func(HELP_TEXT)
                    continue
                elif cmd == "segments":
                    for name in self.available_segments():
                        output_func(f"  {name}")
                    continue
                elif cmd == "segment":
                    name = line[len(parts[0]):].strip()
                    if not name:
                        raise ValueError("usage: segment <name>")
                    self.set_segment_filter(name)
                elif cmd == "dates":
                    if len(parts) == 2 and parts[1].lower() == "all":
                        self.set_date_filter(None, None)
                    elif len(parts) == 3:
                        self.set_date_filter(parts[1], parts[2])
                    else:
                        raise ValueError("usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                elif cmd == "reset":
                    self.reset_filters()
                elif cmd == "show":
                    pass
                else:
                    output_func(f"Unknown command: {cmd}. Type 'help' for commands.")
                    continue
            except ValueError as exc:
                output_func(f"Invalid input: {exc}")
                continue
            output_func(self.render_table())
