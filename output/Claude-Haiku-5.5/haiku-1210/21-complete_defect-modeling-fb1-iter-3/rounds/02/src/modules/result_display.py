"""Result presentation, fairness report generation and TXT export."""

from datetime import datetime

from modules.employee_list import department_code
from modules.fairness_analyzer import FairnessAnalyzer
from utils.console import colorize, format_table
from utils.file_utils import FileUtils

PRIZE_COLORS = ["red", "blue", "green"]


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them to TXT."""

    ALGORITHM_NAME = "A-Res (weighted random sampling)"

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()
        self.analyzer = FairnessAnalyzer()

    def set_results(self, results) -> None:
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        self.results = {name: list(winners) for name, winners in results.items()}

    def display_results(self) -> None:
        """Print winners grouped by prize with colors (First: red, Second: blue, Third: green)."""
        print(self._results_text(colored=True))

    def display_fairness_report(self, employees) -> None:
        """Print the fairness report in English."""
        print(self._fairness_text(employees))

    def generate_report_content(self, employees) -> str:
        """Full TXT report text: header, draw results and fairness report."""
        parts = [
            self._header_text(),
            self._results_text(colored=False),
            self._fairness_text(employees),
        ]
        return "\n\n".join(parts) + "\n"

    def save_report(self, employees) -> str:
        """Save the report to a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        return self.file_utils.save_text("lottery_report", content)

    def _header_text(self) -> str:
        return "\n".join([
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Algorithm: {self.ALGORITHM_NAME}",
        ])

    def _results_text(self, colored: bool) -> str:
        if not self.results:
            return "No draw results available. Please run the lottery first."

        headers = ["No.", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]
        lines = ["DRAW RESULTS"]
        for position, (prize, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[position] if position < len(PRIZE_COLORS) and colored else "default"
            title = f"[{prize}] - {len(winners)} winner(s)"
            lines.append("")
            lines.append(colorize(title, color) if colored else title)
            if not winners:
                lines.append("  No winners.")
                continue
            rows = [
                [i, w["name"], w["employee_id"], department_code(w["employee_id"]),
                 w["score"], w["tenure"]]
                for i, w in enumerate(winners, start=1)
            ]
            table = format_table(headers, rows)
            lines.append(colorize(table, color) if colored else table)
        return "\n".join(lines)

    def _fairness_text(self, employees) -> str:
        a = self.analyzer.analyze(employees, self.results)
        lines = [
            "FAIRNESS REPORT",
            "",
            "1. Participation points (Z-test)",
            f"   Total employees: {a['total']}",
            f"   Overall mean points: {a['overall_mean']:.4f}",
            f"   Overall standard deviation: {a['sigma']:.4f}",
            f"   Number of winners: {a['winner_count']}",
        ]
        if a["winner_count"] == 0:
            lines.append(f"   {a['note']}")
        else:
            lines.append(f"   Winners' mean points: {a['winner_mean']:.4f}")
            lines.append(f"   Z-score: {a['z_score']:.4f}")
            lines.append(f"   p-value (two-tailed): {a['p_value']:.4f}")
            if a["note"]:
                lines.append(f"   Note: {a['note']}")
            if a["significant"]:
                lines.append("   Conclusion: The winners' mean differs significantly from the overall mean (p < 0.05).")
            else:
                lines.append("   Conclusion: No significant difference from the overall mean (p >= 0.05).")

        lines.append("")
        lines.append("2. Department winner ratios vs. department proportions")
        rows = [
            [
                d["code"],
                d["headcount"],
                f"{d['population_ratio'] * 100:.2f}%",
                d["winner_count"],
                f"{d['winner_ratio'] * 100:.2f}%",
                f"{(d['winner_ratio'] - d['population_ratio']) * 100:+.2f} pp",
            ]
            for d in a["departments"]
        ]
        lines.append(format_table(
            ["Department", "Headcount", "Headcount share", "Winners", "Winner share", "Difference"],
            rows,
        ))
        return "\n".join(lines)
