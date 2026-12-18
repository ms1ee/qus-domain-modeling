"""Result visualization, fairness report rendering and TXT export."""

from datetime import datetime

from modules.fairness_analyzer import FairnessAnalyzer, SIGNIFICANCE_LEVEL
from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # First red, Second blue, Third green


class ResultDisplay:
    """Presents draw results and fairness reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()
        self._analyzer = FairnessAnalyzer()

    def set_results(self, results):
        self._results = dict(results) if results else {}

    def display_results(self):
        """Print winners grouped by prize with colors (terminal output)."""
        for line in self._render_results(use_color=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._render_fairness_report(employees):
            print(line)

    def generate_report_content(self, employees):
        """Plain-text content of the TXT result file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        lines.extend(self._render_results(use_color=False))
        lines.append("")
        lines.extend(self._render_fairness_report(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Write the TXT file named LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        file_name = self._file_utils.build_result_file_name()
        return self._file_utils.write_text_file(file_name, content)

    # ------------------------------------------------------------------
    # Rendering helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _colorize(text, color):
        if not color:
            return text
        return f"{color}{text}{ANSI_RESET}"

    def _render_results(self, use_color):
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results.")
            return lines

        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = ""
            if use_color and position < len(PRIZE_COLORS):
                color = PRIZE_COLORS[position]
            lines.append(
                self._colorize(f"[{prize_name}] ({len(winners)} winner(s))", color)
            )
            if not winners:
                lines.append(self._colorize("  No winners drawn.", color))
                continue
            header = (
                f"  {'Index':<6}{'Name':<14}{'Employee ID':<16}"
                f"{'Department':<12}{'Points':<10}{'Tenure(months)':<14}"
            )
            lines.append(self._colorize(header, color))
            for index, employee in enumerate(winners, start=1):
                row = (
                    f"  {index:<6}{employee['name']:<14}{employee['employee_id']:<16}"
                    f"{employee['employee_id'][:2]:<12}{employee['score']:<10}"
                    f"{employee['tenure']:<14}"
                )
                lines.append(self._colorize(row, color))
        return lines

    def _render_fairness_report(self, employees):
        report = self._analyzer.analyze(employees, self._results)
        conclusion = (
            "Statistically consistent with randomness"
            if report.statistically_consistent_with_randomness
            else f"Not statistically consistent with randomness (p <= {SIGNIFICANCE_LEVEL})"
        )
        lines = [
            "=== Fairness Report ===",
            f"Unique winners: {report.winner_count}",
            f"Winner mean participation points: {report.winner_mean_points:.2f}",
            f"Overall mean participation points: {report.overall_mean_points:.2f}",
            f"Z-test p-value (points): {report.z_test_p_value:.4f}",
            f"Chi-square statistic (department): {report.chi_square_value:.4f}",
            f"Chi-square p-value (department): {report.chi_square_p_value:.4f}",
            "Department breakdown:",
            f"  {'Dept':<8}{'Headcount':<12}{'Proportion':<12}{'Winners':<10}{'Expected':<10}",
        ]
        for row in report.department_rows:
            lines.append(
                f"  {row.code:<8}{row.headcount:<12}{row.proportion * 100:<11.2f}%"
                f"{row.winners:<10}{row.expected:<10.2f}"
            )
        lines.append(f"Conclusion: {conclusion}")
        return lines
