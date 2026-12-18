"""Result presentation, fairness report display and TXT export."""

from datetime import datetime

from modules.fairness import FairnessCalculator, SIGNIFICANCE_LEVEL
from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
# Colors by draw position: first prize red, second blue, third green, others default.
POSITION_COLORS = ("\033[31m", "\033[34m", "\033[32m")


class ResultDisplay:
    """Shows draw results and fairness reports, and saves them as TXT files."""

    def __init__(self, file_utils=None, calculator=None, use_color=True):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._calculator = calculator if calculator is not None else FairnessCalculator()
        self._use_color = use_color
        self._results = {}

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print draw results grouped by prize with colors for the top three prizes."""
        print(self._format_results(colored=self._use_color))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print(self._format_fairness(employees))

    def generate_report_content(self, employees):
        """Return the plain text content of the TXT result file."""
        sections = [
            self._format_results(colored=False),
            "",
            self._format_fairness(employees),
        ]
        return "\n".join(sections) + "\n"

    def save_report(self, employees):
        """Save results and fairness report to LotteryResults_YYYYMMDD_HHMMSS.txt. Returns the path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_result_path(datetime.now())
        return self._file_utils.write_text(path, content)

    def _format_results(self, colored):
        if not self._results:
            return "No draw results available."
        lines = ["=== Draw Results ==="]
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = self._color_for(position) if colored else ""
            reset = ANSI_RESET if color else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  No winners.{reset}")
                lines.append("")
                continue
            header = (
                f"  {'No.':<5}{'Name':<12}{'Employee ID':<14}"
                f"{'Department':<12}{'Points':>8}{'Tenure(m)':>11}"
            )
            lines.append(f"{color}{header}{reset}")
            for index, employee in enumerate(winners, start=1):
                row = (
                    f"  {index:<5}{employee['name']:<12}{employee['employee_id']:<14}"
                    f"{employee['employee_id'][:2]:<12}{employee['score']:>8}"
                    f"{employee['tenure']:>11}"
                )
                lines.append(f"{color}{row}{reset}")
            lines.append("")
        return "\n".join(lines).rstrip()

    def _color_for(self, position):
        if position < len(POSITION_COLORS):
            return POSITION_COLORS[position]
        return ""

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for employee in winners:
                key = employee["employee_id"]
                if key not in seen:
                    seen.add(key)
                    unique.append(employee)
        return unique

    def _format_fairness(self, employees):
        winners = self._unique_winners()
        lines = ["=== Fairness Report ==="]
        if not winners:
            lines.append("No winners to evaluate.")
            return "\n".join(lines)

        report = self._calculator.compute(employees, winners)
        lines.extend([
            f"Generated at: {report.generated_at:%Y-%m-%d %H:%M:%S}",
            f"Unique winners: {report.winner_count} of {len(employees)} employees",
            f"Mean participation points - winners: {report.winner_mean_points:.4f}",
            f"Mean participation points - overall: {report.overall_mean_points:.4f}",
            (
                f"Z-test (winners vs overall mean): z = {report.z_value:.4f}, "
                f"p-value = {report.z_test_p_value:.4f}"
            ),
            (
                "Chi-square test (department winner ratio vs headcount ratio): "
                f"chi2 = {report.chi_square_value:.4f}, df = {report.degrees_of_freedom}, "
                f"p-value = {report.chi_square_p_value:.4f}"
            ),
            "",
            "Department breakdown:",
            f"  {'Dept':<6}{'Headcount':>10}{'Headcount%':>12}{'Winners':>9}{'Winner%':>10}",
        ])
        for stat in report.department_stats:
            lines.append(
                f"  {stat.code:<6}{stat.headcount:>10}{stat.headcount_ratio * 100:>11.2f}%"
                f"{stat.winner_count:>9}{stat.winner_ratio * 100:>9.2f}%"
            )
        lines.append("")
        if report.consistent_with_randomness:
            lines.append(
                f"Conclusion: Statistically consistent with randomness (p > {SIGNIFICANCE_LEVEL})."
            )
        else:
            lines.append(
                f"Conclusion: Not statistically consistent with randomness (p <= {SIGNIFICANCE_LEVEL})."
            )
        return "\n".join(lines)
