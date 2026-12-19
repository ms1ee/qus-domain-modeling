"""Command-line tabular display of processed high-value store data."""

import pandas as pd


class DataDisplay:
    """Renders processed analytics rows as a text table."""

    def __init__(self):
        self.data = None

    def load_processed_data(self, df):
        """Store the processed DataFrame and print it as a table."""
        self.data = df.copy() if df is not None else pd.DataFrame()
        if self.data.empty:
            print("No records to display.")
            return

        table = self._build_table(self.data)
        with pd.option_context(
            "display.max_columns", None,
            "display.width", 300,
            "display.max_colwidth", None,
        ):
            print(table.to_string(index=False))
        print(f"\nRows: {len(table)}")

    @staticmethod
    def _build_table(df):
        ordered = df.sort_values(["biz_id", "trans_date"], kind="mergesort").reset_index(drop=True)
        table = pd.DataFrame(index=ordered.index)
        table["Business Group"] = ordered["biz_id"]
        table["Trans Date"] = pd.to_datetime(ordered["trans_date"]).dt.strftime("%Y-%m-%d")
        table["Store ID"] = ordered["store_id"]
        table["Brand"] = ordered["brand_name"]
        table["Org Path"] = ordered["org_path"]
        table["Private Domain"] = ordered["private_domain_type"]
        table["RFM Segment"] = ordered["segment"]
        table["Avg Monthly Amount"] = pd.to_numeric(ordered["monetary"], errors="coerce").round(2)
        table["Value Tag"] = ordered["value_tag"]
        table["Data Detail Link"] = ordered["detail_link"]
        return table

    def show_segment_statistics(self, stats_df):
        """Print segment statistics (store count and amount contribution proportions)."""
        if stats_df is None or stats_df.empty:
            print("No segment statistics available.")
            return
        table = pd.DataFrame(
            {
                "RFM Segment": stats_df["segment"],
                "Stores": stats_df["store_count"],
                "Store Share": (stats_df["store_count_proportion"] * 100).round(2).astype(str) + "%",
                "Amount": stats_df["amount"].round(2),
                "Amount Share": (stats_df["amount_contribution_proportion"] * 100)
                .round(2).astype(str) + "%",
            }
        )
        with pd.option_context("display.max_columns", None, "display.width", 300):
            print(table.to_string(index=False))
