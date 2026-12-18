"""CSV export of analysis results with field description headers."""

import csv
import os


class CSVExporter:
    def __init__(self, output_path, include_header=True, encoding="utf-8-sig"):
        self.output_path = output_path
        self.include_header = include_header
        self.encoding = encoding

    def export_sections(self, sections):
        """Write several named sections into one CSV file.

        Each section is a dict with keys:
            title: section name
            description: list of (field_name, field_description)
            columns: list of column names
            rows: list of row lists
        """
        directory = os.path.dirname(os.path.abspath(self.output_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.output_path, "w", newline="", encoding=self.encoding) as fh:
            writer = csv.writer(fh)
            for index, section in enumerate(sections):
                if index:
                    writer.writerow([])
                writer.writerow(["# section", section["title"]])
                for field_name, description in section.get("description", []):
                    writer.writerow(["# field", field_name, description])
                if self.include_header:
                    writer.writerow(section["columns"])
                writer.writerows(section["rows"])
        return self.output_path


def _table(title, description, records):
    columns = [name for name, _ in description]
    rows = [[record.get(name) for name in columns] for record in records]
    return {"title": title, "description": description, "columns": columns, "rows": rows}


def build_default_sections(analytics, days=None):
    """Builds all analysis sections ready for CSV export."""
    days = days or analytics.analysis_window_days
    sections = []

    ranking = analytics.get_activity_ranking(days)
    sections.append(_table(
        "activity_ranking",
        [
            ("rank", "activity rank (1 = most battles)"),
            ("player_name", "player name"),
            ("battle_count", f"battles started in the last {days} days"),
        ],
        [{"rank": i, "player_name": n, "battle_count": c} for i, (n, c) in enumerate(ranking, 1)],
    ))

    sections.append(_table(
        "win_rate_by_month",
        [
            ("player_id", "player id"),
            ("game_type", "game type"),
            ("period_type", "period type"),
            ("period_value", "statistic period"),
            ("games", "finished games"),
            ("wins", "wins"),
            ("win_rate", "win rate (0-1)"),
        ],
        analytics.get_win_rate_by_period("monthly"),
    ))

    sections.append(_table(
        "win_rate_by_opponent_level",
        [
            ("player_id", "player id"),
            ("game_type", "game type"),
            ("opponent_level", "opponent level"),
            ("games", "finished games"),
            ("wins", "wins"),
            ("win_rate", "win rate (0-1)"),
        ],
        analytics.get_win_rate_by_opponent_level(),
    ))

    heatmap = analytics.get_opening_heatmap("gomoku")
    cells = []
    for r, row in enumerate(heatmap["counts"]):
        for c, value in enumerate(row):
            if value:
                cells.append({"position": f"{'ABCDEFGHIJKLMNO'[c]}{r + 1}", "count": value})
    sections.append(_table(
        "opening_heatmap",
        [("position", "board position (column letter + row number)"),
         ("count", "number of moves played at this position")],
        cells,
    ))

    patterns = analytics.mine_sequence_patterns("gomoku")
    sections.append(_table(
        "frequent_sequences",
        [("sequence", "move sequence"),
         ("support", "number of games containing the sequence"),
         ("algorithm", "mining algorithm")],
        patterns,
    ))
    return sections
