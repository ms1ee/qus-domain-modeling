"""Result presentation, fairness analysis and report generation."""

import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import z_test_mean


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them to TXT."""

    RESET = "\033[0m"
    # Colors by prize position: first red, second blue, third green, others default.
    COLORS = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._results = {}
        if os.name == "nt":
            os.system("")  # enable ANSI escape handling on Windows terminals

    def set_results(self, results):
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def has_results(self):
        return bool(self._results)

    # ------------------------------------------------------------------ results view
    def display_results(self):
        """Print winners grouped by prize with colors per prize."""
        if not self._results:
            print("No draw results available.")
            return
        for line in self._render_results(colored=True):
            print(line)

    def _render_results(self, colored):
        lines = ["", "=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        header = (f"{'No.':<5}{'Name':<12}{'Employee ID':<14}{'Dept':<6}"
                  f"{'Points':>8}{'Tenure(m)':>11}")
        for position, (name, winners) in enumerate(self._results.items()):
            color = self.COLORS.get(position, "") if colored else ""
            reset = self.RESET if color else ""
            lines.append("")
            lines.append(f"{color}--- {name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  (no winners){reset}")
                continue
            lines.append(f"{color}{header}{reset}")
            for index, emp in enumerate(winners, start=1):
                lines.append(
                    f"{color}{index:<5}{self._text(emp, 'name'):<12}"
                    f"{self._text(emp, 'employee_id'):<14}"
                    f"{self._department(emp):<6}"
                    f"{self._number(emp, 'score'):>8}"
                    f"{self._number(emp, 'tenure'):>11}{reset}"
                )
        return lines

    # ------------------------------------------------------------------ fairness
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full report text (draw results and fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        ]
        lines.extend(self._render_results(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report to a TXT file and return its absolute path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path("lottery_report")
        return self._file_utils.write_text(path, content)

    # ------------------------------------------------------------------ helpers
    def _all_winners(self):
        winners = []
        for entries in self._results.values():
            winners.extend(entries)
        return winners

    @staticmethod
    def _text(employee, key):
        value = employee.get(key, "")
        return "" if value is None else str(value)

    @staticmethod
    def _number(employee, key):
        value = employee.get(key, 0)
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _department(employee):
        dept = employee.get("department")
        if dept:
            return str(dept)
        return str(employee.get("employee_id", ""))[:2]

    def _fairness_lines(self, employees):
        employees = list(employees or [])
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return lines
        winners = self._all_winners()
        if not winners:
            lines.append("No winners recorded; fairness test is not applicable.")
            return lines

        population_scores = [self._number(e, "score") for e in employees]
        winner_scores = [self._number(w, "score") for w in winners]
        sample_mean, pop_mean, sigma, z_value, p_value = z_test_mean(
            winner_scores, population_scores)

        lines.append(f"Population size: {len(employees)}")
        lines.append(f"Winning entries analysed: {len(winners)}")
        lines.append("Z-test: mean participation points of winners vs. overall mean")
        lines.append(f"Mean points of winners: {sample_mean:.2f}")
        lines.append(f"Mean points of all employees: {pop_mean:.2f}")
        lines.append(f"Population standard deviation: {sigma:.4f}")
        lines.append(f"Z statistic: {z_value:.4f}")
        lines.append(f"Two-sided p-value: {p_value:.4f}")
        if p_value >= 0.05:
            conclusion = ("No significant difference at alpha = 0.05 "
                          "(winners are consistent with the overall population).")
        else:
            conclusion = ("Significant difference at alpha = 0.05 "
                          "(winners' mean points deviate from the overall mean).")
        lines.append(f"Conclusion: {conclusion}")
        lines.append("")
        lines.append("Department representation (winners vs. department proportion):")
        header = (f"{'Dept':<6}{'Headcount':>10}{'Pop %':>10}{'Winners':>9}"
                  f"{'Win %':>10}{'Diff (pp)':>11}")
        lines.append(header)
        lines.append("-" * len(header))
        pop_counts = Counter(self._department(e) for e in employees)
        win_counts = Counter(self._department(w) for w in winners)
        total_pop = len(employees)
        total_win = len(winners)
        for dept in sorted(pop_counts):
            pop_pct = pop_counts[dept] / total_pop * 100.0
            win_count = win_counts.get(dept, 0)
            win_pct = win_count / total_win * 100.0
            lines.append(
                f"{dept:<6}{pop_counts[dept]:>10}{pop_pct:>9.2f}%{win_count:>9}"
                f"{win_pct:>9.2f}%{win_pct - pop_pct:>+11.2f}"
            )
        return lines
