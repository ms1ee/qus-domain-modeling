"""Result presentation, fairness report output and TXT export."""

from datetime import datetime

from modules.fairness import FairnessAnalyzer
from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
PRIZE_COLORS = [("red", "\033[31m"), ("blue", "\033[34m"), ("green", "\033[32m")]


def prize_color(index):
    """(color name, ANSI code) for the prize at the given 0-based index."""
    if index < len(PRIZE_COLORS):
        return PRIZE_COLORS[index]
    return ("default", "")


def _colorize(text, code):
    return f"{code}{text}{ANSI_RESET}" if code else text


class ResultDisplay:
    """Displays draw results and fairness reports; saves them to TXT files."""

    REPORT_DIR = "output"
    REPORT_PREFIX = "lottery_report"

    def __init__(self):
        self._results = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()

    def set_results(self, results):
        """results: as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(group) for name, group in results.items()}

    def display_results(self, colored=True):
        for line in self._result_lines(colored):
            print(line)

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        return self._file_utils.write_timestamped_text(
            content, self.REPORT_DIR, self.REPORT_PREFIX)

    def _all_winners(self):
        winners = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    def _result_lines(self, colored):
        if not self._results:
            return ["No draw results available."]
        lines = []
        for index, (prize_name, group) in enumerate(self._results.items()):
            _, code = prize_color(index) if colored else ("default", "")
            header = f"=== {prize_name} ({len(group)} winner(s)) ==="
            lines.append(_colorize(header, code))
            if not group:
                lines.append("  (no winners: no eligible candidates or draw terminated)")
            for position, employee in enumerate(group, start=1):
                text = (f"  {position}. {employee['name']} | ID: {employee['employee_id']} | "
                        f"Dept: {employee['employee_id'][:2]} | "
                        f"Points: {employee['score']} | Tenure: {employee['tenure']} months")
                lines.append(_colorize(text, code))
        return lines

    def _fairness_lines(self, employees):
        if not employees:
            return ["No employee data available for the fairness report."]
        report = self._analyzer.analyze(employees, self._all_winners())
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {report.generated_at:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {len(employees)}",
            f"Total winners evaluated: {report.winner_count}",
            (f"Mean participation points - winners: {report.winner_mean_points:.2f}, "
             f"overall: {report.overall_mean_points:.2f}"),
            "Department comparison (code | headcount | proportion | winners | winner ratio):",
        ]
        for row in report.department_rows:
            lines.append(
                f"  {row.code} | {row.headcount} | {row.proportion:.2%} | "
                f"{row.winners} | {row.winner_ratio:.2%}")
        lines.append("Statistical tests:")
        for test in report.tests:
            if not test.applicable:
                lines.append(f"  {test.name}: not applicable (insufficient winners)")
                continue
            verdict = "PASS" if test.passed else "FAIL"
            lines.append(
                f"  {test.name}: statistic={test.statistic:.4f}, "
                f"p-value={test.p_value:.4f}, alpha={test.significance_level} -> {verdict}")
        result_text = "REASONABLE" if report.is_reasonable else "NOT REASONABLE / UNCONFIRMED"
        lines.append(f"Result: {result_text}")
        lines.append(f"Conclusion: {report.conclusion}")
        return lines
