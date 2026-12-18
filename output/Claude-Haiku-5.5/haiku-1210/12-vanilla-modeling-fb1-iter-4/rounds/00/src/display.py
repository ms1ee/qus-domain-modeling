"""Command-line display, drill-down links, filtering and interactive query."""

import pandas as pd

try:
    from src.data_processor import compute_segment_statistics, SEGMENT_ORDER
except ImportError:  # pragma: no cover - fallback when run from inside src/
    from data_processor import compute_segment_statistics, SEGMENT_ORDER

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
    "amount",
]

HELP_TEXT = (
    "Commands:\n"
    "  segments                     show segment statistics\n"
    "  segment <name>               filter by RFM segment type, e.g. segment High-Value Customer\n"
    "  dates <start> <end>          filter by transaction date range (YYYY-MM-DD)\n"
    "  all                          show all records\n"
    "  help                         show this help\n"
    "  quit                         exit"
)


def _normalize_name(name):
    return " ".join(str(name).replace("-", " ").lower().split())


class DataDisplay:
    """Presents processed store-level transaction data as tables."""

    def __init__(self):
        self._data = None

    # ------------------------------------------------------------- loading
    def load_processed_data(self, df):
        if df is None:
            raise ValueError("processed data is None")
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"processed data is missing columns: {missing}")
        self._data = self._normalize(df)

    def _require_data(self):
        if self._data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")
        return self._data

    @staticmethod
    def _normalize(df):
        data = df.copy()
        data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        if "detail_link" not in data.columns:
            if "git_repo" not in data.columns:
                raise ValueError("either detail_link or git_repo column is required")
            data["detail_link"] = (
                "repo://"
                + data["git_repo"].astype(str)
                + "/detail?store_id="
                + data["store_id"].astype(str)
                + "&date="
                + data["trans_date"].dt.strftime("%Y-%m-%d")
            )
        return data

    # --------------------------------------------------------------- tables
    @staticmethod
    def _format_table(df):
        """Rows organised by biz_id and trans_date; link column at the end."""
        ordered = df.sort_values(["biz_id", "trans_date", "store_id"]).reset_index(drop=True)
        return pd.DataFrame(
            {
                "Biz ID": ordered["biz_id"].astype(str),
                "Trans Date": ordered["trans_date"].dt.strftime("%Y-%m-%d"),
                "Store ID": ordered["store_id"].astype(str),
                "Brand": ordered["brand_name"],
                "Org Path": ordered["org_path"],
                "Private Domain Type": ordered["private_domain_type"],
                "RFM Segment": ordered["segment"],
                "Avg Monthly Amount": ordered["monetary"].astype(float).round(2),
                "Value Tag": ordered["value_tag"],
                "Data Detail Link": ordered["detail_link"],
            }
        )

    def build_table(self, data=None):
        """Full display table. If data is given it is normalised and used instead."""
        source = self._require_data() if data is None else self._normalize(data)
        return self._format_table(source)

    def resolve_segment(self, name):
        """Return the canonical segment name matching `name` (case-insensitive)."""
        target = _normalize_name(name)
        for segment in SEGMENT_ORDER:
            if _normalize_name(segment) == target:
                return segment
        return None

    def filter_by_segment(self, segment_name):
        data = self._require_data()
        canonical = self.resolve_segment(segment_name)
        if canonical is None:
            raise ValueError(f"unknown segment type: {segment_name}")
        subset = data[data["segment"] == canonical]
        return self._format_table(subset)

    def filter_by_date_range(self, start, end):
        data = self._require_data()
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        if start_ts > end_ts:
            raise ValueError("start date must not be later than end date")
        mask = (data["trans_date"] >= start_ts) & (data["trans_date"] <= end_ts)
        return self._format_table(data[mask])

    def segment_statistics_table(self):
        self._require_data()
        stats = compute_segment_statistics(self._data).copy()
        stats["store_count_proportion"] = (stats["store_count_proportion"] * 100).round(2)
        stats["amount_contribution_proportion"] = (
            stats["amount_contribution_proportion"] * 100
        ).round(2)
        return stats.rename(
            columns={
                "segment_name": "RFM Segment",
                "store_count": "Store Count",
                "store_count_proportion": "Store Share (%)",
                "amount_contribution_proportion": "Amount Share (%)",
            }
        )

    # -------------------------------------------------------------- output
    @staticmethod
    def render(table):
        if table is None or table.empty:
            return "No matching records."
        return f"{len(table)} row(s)\n" + table.to_string(index=False)

    def show(self, table=None, output_func=print):
        if table is None:
            table = self.build_table()
        output_func(self.render(table))

    # --------------------------------------------------------- interactive
    def run_interactive(self, input_func=input, output_func=print):
        self._require_data()
        output_func("Interactive query mode. Type 'help' for commands.")
        while True:
            try:
                line = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output_func("")
                break

            line = (line or "").strip()
            if not line:
                continue

            parts = line.split(maxsplit=1)
            command = parts[0].lower()
            argument = parts[1].strip() if len(parts) > 1 else ""

            if command in ("quit", "exit", "q"):
                break
            elif command == "help":
                output_func(HELP_TEXT)
            elif command == "segments":
                output_func(self._safe_render(self.segment_statistics_table))
            elif command == "segment":
                if not argument:
                    output_func("Usage: segment <name>")
                    continue
                try:
                    output_func(self.render(self.filter_by_segment(argument)))
                except ValueError as exc:
                    output_func(f"{exc}. Available: {', '.join(SEGMENT_ORDER)}")
            elif command == "dates":
                tokens = argument.split()
                if len(tokens) != 2:
                    output_func("Usage: dates <start YYYY-MM-DD> <end YYYY-MM-DD>")
                    continue
                try:
                    output_func(self.render(self.filter_by_date_range(tokens[0], tokens[1])))
                except ValueError as exc:
                    output_func(f"Invalid date range: {exc}")
            elif command == "all":
                self.show(output_func=output_func)
            else:
                output_func(f"Unknown command '{command}'. Type 'help' for commands.")

    def _safe_render(self, table_factory):
        try:
            table = table_factory()
        except Exception as exc:  # defensive: keep interactive loop alive
            return f"Unable to compute statistics: {exc}"
        return self.render(table)
