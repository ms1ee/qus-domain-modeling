"""Result presentation, fairness report generation and TXT export."""

from datetime import datetime

from modules.employee_manager import department_of
from modules.fairness_analyzer import FairnessAnalyzer
from utils.console import colorize, format_table
from utils.file_utils import FileUtils

PRIZE_COLORS = ["red", "blue", "green"]
RESULT_HEADERS = ["Index", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self, file_utils: FileUtils | None = None, analyzer: FairnessAnalyzer | None = None,
                 output_dir: str = "output"):
        self.file_utils = file_utils or FileUtils()
        self.analyzer = analyzer or FairnessAnalyzer()
        self.output_dir = output_dir
        self._results: dict[str, list[dict]] = {}

    def set_results(self, results) -> None:
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = dict(results) if results else {}

    def has_results(self) -> bool:
        return bool(self._results)

    def display_results(self) -> None:
        """Print winners grouped by prize with per-prize terminal colors."""
        for line in self._result_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees) -> None:
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees) -> str:
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        content = self.generate_report_content(employees)
        path = self.file_utils.build_timestamped_path(self.output_dir, "lottery_report", ".txt")
        return self.file_utils.write_text(path, content)

    # ----------------------------------------------------------------- helpers
    def _result_lines(self, colored: bool) -> list[str]:
        lines = ["== Draw Results =="]
        if not self._results:
            lines.append("No draw results available.")
            return lines

        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if colored and index < len(PRIZE_COLORS) else None
            block = [f"[{prize_name}] {len(winners)} winner(s)"]
            if winners:
                rows = [
                    [
                        str(position),
                        winner["name"],
                        winner["employee_id"],
                        department_of(winner["employee_id"]),
                        str(winner["score"]),
                        str(winner["tenure"]),
                    ]
                    for position, winner in enumerate(winners, start=1)
                ]
                block.append(format_table(RESULT_HEADERS, rows))
            else:
                block.append("(no winners: not enough eligible candidates or draw terminated)")
            for text in "\n".join(block).splitlines():
                lines.append(colorize(text, color))
            lines.append("")
        return lines

    def _fairness_lines(self, employees) -> list[str]:
        lines = ["== Fairness Report =="]
        analysis = self.analyzer.analyze(employees, self._results)
        if analysis["winner_count"] == 0:
            lines.append("No winners recorded; fairness analysis is unavailable.")
            lines.append("Z-test: not applicable (no winners).")
            lines.append("p-value: not applicable (no winners).")
            return lines

        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Winner entries analyzed: {analysis['winner_count']}")
        lines.append(f"Mean points of winners: {analysis['winner_mean']:.2f}")
        lines.append(f"Overall mean points: {analysis['overall_mean']:.2f}")

        if analysis["z_score"] is None:
            lines.append("Z-test: not applicable (population standard deviation of points is zero).")
            lines.append("p-value: not applicable.")
        else:
            p_value = analysis["p_value"]
            lines.append(f"Z-test z-score: {analysis['z_score']:.4f}")
            lines.append(f"p-value (two-tailed): {p_value:.4f}")
            if p_value < 0.05:
                lines.append("Conclusion: winners' points differ significantly from the overall mean (alpha = 0.05).")
            else:
                lines.append("Conclusion: no significant difference from the overall mean (alpha = 0.05).")

        lines.append("Department ratio comparison (winner ratio vs. department proportion):")
        rows = [
            [
                row["code"],
                str(row["headcount"]),
                f"{row['department_proportion']:.2%}",
                str(row["winners"]),
                f"{row['winner_ratio']:.2%}",
            ]
            for row in analysis["department_ratios"]
        ]
        lines.append(format_table(["Dept", "Headcount", "Headcount %", "Winners", "Winner %"], rows))
        return lines
