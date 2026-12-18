"""Command-line tabular display and interactive query of processed store data."""
import pandas as pd

DISPLAY_COLUMNS = [
    "biz_id",
    "trans_date",
    "store_id",
    "brand_name",
    "org_path",
    "private_domain_type",
    "segment",
    "avg_monthly_amount",
    "value_tag",
    "record_link",
    "detail_link",
]


class DataDisplay:
    """Presents processed data in tabular form and supports interactive filtering."""

    def __init__(self):
        self.data = None
        self._filters = {"segment": None, "start": None, "end": None}

    # ------------------------------------------------------------------ loading
    def load_processed_data(self, df):
        """Store the processed DataFrame (output of DataProcessor.process_all)."""
        if df is None:
            raise ValueError("processed data is None")
        data = df.copy()
        if "trans_date" in data.columns:
            data["trans_date"] = pd.to_datetime(data["trans_date"], errors="coerce")
        if "monetary" in data.columns and "avg_monthly_amount" not in data.columns:
            data["avg_monthly_amount"] = data["monetary"]
        self.data = data.reset_index(drop=True)

    def _check_loaded(self):
        if self.data is None:
            raise RuntimeError("No processed data loaded. Call load_processed_data() first.")

    # ------------------------------------------------------------- table build
    def build_table(self, df=None):
        """Build the display table ordered by biz_id and trans_date."""
        self._check_loaded()
        base = (self.data if df is None else df).copy()
        if base.empty:
            return pd.DataFrame(columns=DISPLAY_COLUMNS)

        if "monetary" in base.columns and "avg_monthly_amount" not in base.columns:
            base["avg_monthly_amount"] = base["monetary"]
        if "record_link" not in base.columns and {"git_repo", "store_id", "trans_date"} <= set(base.columns):
            base["record_link"] = (
                "repo://"
                + base["git_repo"].astype(str)
                + "/"
                + base["store_id"].astype(str)
                + "?date="
                + pd.to_datetime(base["trans_date"]).dt.strftime("%Y-%m-%d")
            )

        base = base.sort_values(["biz_id", "trans_date"], kind="mergesort")
        columns = [c for c in DISPLAY_COLUMNS if c in base.columns]
        table = base[columns].reset_index(drop=True)
        if "trans_date" in table.columns:
            table["trans_date"] = pd.to_datetime(table["trans_date"]).dt.strftime("%Y-%m-%d")
        return table

    def render(self, df=None):
        """Return the table as a printable string."""
        table = self.build_table(df)
        if table.empty:
            return "No records matched the current filters."
        return table.to_string(index=False)

    # ----------------------------------------------------------------- filters
    def filter_by_segment(self, segment):
        """Return rows whose segment matches (case-insensitive)."""
        self._check_loaded()
        if not segment:
            return self.data
        mask = self.data["segment"].astype(str).str.lower() == str(segment).strip().lower()
        return self.data[mask]

    def filter_by_date_range(self, start=None, end=None):
        """Return rows with trans_date within [start, end] (inclusive; either bound optional)."""
        self._check_loaded()
        result = self.data
        if start:
            result = result[result["trans_date"] >= pd.to_datetime(start)]
        if end:
            result = result[result["trans_date"] <= pd.to_datetime(end)]
        return result

    def apply_filters(self):
        """Apply the currently active filters."""
        self._check_loaded()
        result = self.data
        if self._filters["segment"]:
            result = self.filter_by_segment(self._filters["segment"])
        if self._filters["start"] or self._filters["end"]:
            mask_df = self.filter_by_date_range(self._filters["start"], self._filters["end"])
            result = result[result.index.isin(mask_df.index)]
        return result

    # -------------------------------------------------------------- statistics
    def segment_statistics(self):
        """Store count proportion and transaction amount contribution per segment."""
        self._check_loaded()
        data = self.data.dropna(subset=["segment"])
        if data.empty:
            return pd.DataFrame(
                columns=["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]
            )

        store_count = data.groupby("segment")["store_id"].nunique()
        amount_total = data.groupby("segment")["amount"].sum()
        total_stores = data["store_id"].nunique()
        total_amount = data["amount"].sum()

        stats = pd.DataFrame(
            {
                "store_count": store_count,
                "amount_total": amount_total,
            }
        )
        stats = stats.reindex([s for s in self._segment_order() if s in stats.index])
        stats["store_ratio"] = stats["store_count"] / total_stores if total_stores else 0.0
        stats["amount_ratio"] = stats["amount_total"] / total_amount if total_amount else 0.0
        stats = stats.reset_index().rename(columns={"index": "segment"})
        return stats[["segment", "store_count", "store_ratio", "amount_total", "amount_ratio"]]

    @staticmethod
    def _segment_order():
        return [
            "High-Value Customer",
            "Important Retention Customer",
            "Important Development Customer",
            "Important Recovery Customer",
            "General Value Customer",
            "General Retained Customer",
            "General Development Customer",
            "General New Customer",
        ]

    # ------------------------------------------------------------- interactive
    def _print_help(self, output):
        output("Commands:")
        output("  segment <name>            filter by segment type, e.g. segment High-Value Customer")
        output("  dates <start> <end>       filter by trans_date range (YYYY-MM-DD); use - for open bound")
        output("  clear                     clear all filters")
        output("  stats                     show segment statistics")
        output("  help                      show this help")
        output("  quit                      exit")

    def interactive_query(self, input_func=input, output_func=print):
        """Interactive loop: each command updates the filters and re-renders the table."""
        self._check_loaded()
        output = output_func
        self._print_help(output)
        output(self.render(self.apply_filters()))

        while True:
            try:
                raw = input_func("query> ")
            except (EOFError, KeyboardInterrupt):
                output("")
                break

            cmd = (raw or "").strip()
            if not cmd:
                continue
            parts = cmd.split()
            verb = parts[0].lower()

            if verb in ("quit", "exit"):
                break
            elif verb == "help":
                self._print_help(output)
                continue
            elif verb == "segment":
                name = cmd[len(parts[0]):].strip()
                self._filters["segment"] = name or None
            elif verb == "dates":
                if len(parts) != 3:
                    output("Usage: dates <start> <end>")
                    continue
                start = None if parts[1] == "-" else parts[1]
                end = None if parts[2] == "-" else parts[2]
                self._filters["start"] = start
                self._filters["end"] = end
            elif verb == "clear":
                self._filters = {"segment": None, "start": None, "end": None}
            elif verb == "stats":
                output(self.segment_statistics().to_string(index=False))
                continue
            else:
                output(f"Unknown command: {cmd}")
                continue

            filtered = self.apply_filters()
            output(f"Active filters: {self._filters}")
            output(self.render(filtered))
