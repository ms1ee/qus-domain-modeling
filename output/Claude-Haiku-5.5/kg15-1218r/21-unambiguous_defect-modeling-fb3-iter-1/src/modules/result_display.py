"""Result presentation, fairness report display and TXT export."""
from __future__ import annotations

from datetime import datetime

from modules.fairness import FairnessAnalyzer, FairnessReport
from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
# First prize: red, second prize: blue, third prize: green, others: default color.
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")
REPORT_PREFIX = "lottery_result"
TABLE_HEADER = (
    f"    {'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<8}"
    f"{'Points':>8}{'Tenure(mo)':>12}"
)


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT."""

    def __init__(self) -> None:
        self._results: dict[str, list[dict]] = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()

    def set_results(self, results) -> None:
        """results: as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self, use_color: bool = True) -> None:
        """Print the winners grouped by prize with colors for the top three prizes."""
        if not self._results:
            print("No draw results available. Please run a lottery first.")
            return
        print(self._format_results(use_color=use_color))

    def display_fairness_report(self, employees) -> None:
        """Print the fairness report in English. employees: the full employee list."""
        if not self._results:
            print("No draw results available. Please run a lottery first.")
            return
        report = self._analyzer.analyze(employees, self._results)
        print(self._format_fairness(report))

    def generate_report_content(self, employees) -> str:
        """Plain-text content (no colors) of the results and fairness report."""
        report = self._analyzer.analyze(employees, self._results)
        header = [
            "=" * 70,
            "Cheng Qingdao District 1 Lottery - Results and Fairness Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "=" * 70,
        ]
        return "\n".join(
            header
            + [""]
            + [self._format_results(use_color=False)]
            + [""]
            + [self._format_fairness(report)]
            + [""]
        )

    def save_report(self, employees) -> str:
        """Save the report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_text_file(content, REPORT_PREFIX)

    # ------------------------------------------------------------- formatting
    def _format_results(self, use_color: bool) -> str:
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No results.")
            return "\n".join(lines)
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if use_color and index < len(PRIZE_COLORS) else ""
            reset = ANSI_RESET if color else ""
            lines.append(f"{color}[{prize_name}] ({len(winners)} winner(s)){reset}")
            if not winners:
                lines.append("  No winners drawn (not enough eligible candidates).")
            else:
                lines.append(TABLE_HEADER)
            for position, winner in enumerate(winners, start=1):
                department = str(winner["employee_id"])[:2]
                lines.append(
                    f"    {position:<5}{winner['name']:<14}{str(winner['employee_id']):<14}"
                    f"{department:<8}{winner['score']:>8}{winner['tenure']:>12}"
                )
            lines.append("")
        return "\n".join(lines).rstrip()

    def _format_fairness(self, report: FairnessReport) -> str:
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {report.generated_at.strftime('%Y-%m-%d %H:%M:%S')}",
        ]
        for number, test in enumerate(report.tests, start=1):
            lines.append(f"Test {number}: {test.test_name}")
            lines.append(f"  Subject: {test.subject}")
            lines.append(f"  Sample size: {test.sample_size}")
            if test.computed:
                statistic = "n/a" if test.statistic is None else f"{test.statistic:.4f}"
                lines.append(f"  Statistic: {statistic}")
                lines.append(f"  Degrees of freedom: {test.degrees_of_freedom:g}")
                lines.append(f"  p-value: {test.p_value:.4f}")
                lines.append(f"  Significance level: {test.significance_level}")
                outcome = (
                    "PASS (no significant deviation)"
                    if test.passed
                    else "FAIL (significant deviation)"
                )
                lines.append(f"  Result: {outcome}")
            else:
                lines.append("  Result: NOT COMPUTED")
            if test.note:
                lines.append(f"  Note: {test.note}")
        marking = "RANDOM" if report.is_reasonable else "NOT RANDOM"
        lines.append(f"Randomness marking: {marking}")
        lines.append(f"Result is reasonable: {'YES' if report.is_reasonable else 'NO'}")
        lines.append(f"Verdict: {report.verdict}")
        for note in report.notes:
            lines.append(f"Note: {note}")
        return "\n".join(lines)
