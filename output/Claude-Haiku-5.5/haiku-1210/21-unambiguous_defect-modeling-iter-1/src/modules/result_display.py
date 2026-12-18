"""Result presentation (colored terminal output), fairness report and TXT export."""

import os
import sys
from datetime import datetime

from modules.fairness_analyzer import FairnessAnalyzer
from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
# First Prize: red, Second Prize: blue, Third Prize: green, others: default.
PRIZE_COLORS = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them as TXT."""

    TITLE = "Cheng Qingdao District 1 Lottery Result"

    def __init__(self):
        self.results = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()

    def set_results(self, results):
        self.results = {name: list(group) for name, group in (results or {}).items()}

    def display_results(self):
        """Print winners grouped by prize with colors."""
        if sys.platform.startswith("win"):
            os.system("")  # enables ANSI escape codes on Windows terminals
        for line in self._result_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        lines = [
            self.TITLE,
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "===== Draw Results =====",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path("lottery_report", "txt")
        return self._file_utils.write_text(path, content)

    def _result_lines(self, colored):
        if not self.results:
            return ["No draw results available. Please run a lottery first."]
        lines = []
        for position, (prize_name, group) in enumerate(self.results.items()):
            color = PRIZE_COLORS.get(position, "") if colored else ""
            reset = ANSI_RESET if color else ""
            lines.append(f"{color}--- {prize_name} ({len(group)} winner(s)) ---{reset}")
            lines.append(f"{'No.':>4}  {'Name':<12}{'Employee ID':<14}{'Dept':<6}"
                         f"{'Points':>8}{'Tenure(m)':>11}")
            if not group:
                lines.append("  (no winners: draw terminated or not enough candidates)")
            for index, employee in enumerate(group, 1):
                department = employee.get("department", employee["employee_id"][:2])
                lines.append(
                    f"{color}{index:>4}  {employee['name']:<12}{employee['employee_id']:<14}"
                    f"{department:<6}{employee['score']:>8}{employee['tenure']:>11}{reset}")
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        if not self.results:
            return ["No draw results available. Fairness report cannot be generated."]
        if not employees:
            return ["No employee data available. Fairness report cannot be generated."]
        analysis = self._analyzer.analyze(employees, self.results)
        lines = [
            "===== Fairness Report =====",
            f"Population size: {analysis['population_size']}",
            f"Overall mean participation points: {analysis['overall_mean']:.2f}",
            f"Number of winners: {analysis['winner_count']}",
        ]
        if analysis["winner_mean"] is None:
            lines.append("Winners' mean participation points: N/A")
        else:
            lines.append(f"Winners' mean participation points: {analysis['winner_mean']:.2f}")
        lines.append("")
        for index, test in enumerate(analysis["tests"], 1):
            significant = "Yes" if test["p_value"] < FairnessAnalyzer.ALPHA else "No"
            lines.append(f"Test {index}: {test['test_name']}")
            lines.append(f"  Statistic: {test['statistic']:.4f}")
            lines.append(f"  p-value: {self._format_p(test['p_value'])}")
            lines.append(f"  Significant at alpha = 0.05: {significant}")
        lines.append("")
        lines.append("Department breakdown (headcount proportion vs winner ratio):")
        lines.append(f"  {'Dept':<6}{'Headcount':>10}{'Proportion':>12}{'Winners':>9}{'Win Ratio':>11}")
        for row in analysis["department_rows"]:
            lines.append(
                f"  {row['code']:<6}{row['headcount']:>10}{row['proportion'] * 100:>11.2f}%"
                f"{row['winners']:>9}{row['winner_ratio'] * 100:>10.2f}%")
        lines.append("")
        for note in analysis["notes"]:
            lines.append(f"Note: {note}")
        marks = {
            True: "[REASONABLE]",
            False: "[REVIEW RECOMMENDED]",
            None: "[INSUFFICIENT DATA]",
        }
        lines.append(f"Conclusion {marks[analysis['is_reasonable']]}: {analysis['conclusion']}")
        return lines

    @staticmethod
    def _format_p(p_value):
        if p_value < 0.0001:
            return "<0.0001"
        return f"{p_value:.4f}"
