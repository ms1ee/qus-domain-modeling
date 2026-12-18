"""Result presentation, fairness report generation and TXT export."""

import os
from collections import Counter
from datetime import datetime

from modules.employee_manager import department_of
from modules.fairness import chi_square_test, z_test_mean
from utils.file_utils import FileUtils


RED = "\033[31m"
BLUE = "\033[34m"
GREEN = "\033[32m"
RESET = "\033[0m"

PRIZE_COLORS = {
    "first prize": RED,
    "second prize": BLUE,
    "third prize": GREEN,
}

SIGNIFICANCE_LEVEL = 0.05
MARK_CONSISTENT = "Statistically consistent with randomness"
MARK_DEVIATION = "Statistically significant deviation (p <= 0.05)"


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        if not results:
            self._results = {}
            return
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print winners grouped by prize with colors per prize level."""
        if not self._results:
            print("No draw results available.")
            return
        for prize_name, winners in self._results.items():
            color = PRIZE_COLORS.get(prize_name.strip().lower(), "")
            reset = RESET if color else ""
            for line in self._group_lines(prize_name, winners):
                print(f"{color}{line}{reset}")
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the text content of the TXT report file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        if not self._results:
            lines.append("No draw results available.")
            lines.append("")
        for prize_name, winners in self._results.items():
            lines.extend(self._group_lines(prize_name, winners))
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report to LotteryResults_YYYYMMDD_HHMMSS.txt in the current directory and return its path."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.build_report_filename()
        path = os.path.join(os.getcwd(), filename)
        return self._file_utils.write_text(path, content)

    # ----- internal helpers -----

    def _group_lines(self, prize_name, winners):
        lines = [f"=== {prize_name} ({len(winners)} winner(s)) ==="]
        if not winners:
            lines.append("  No winners drawn.")
            return lines
        lines.append(f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}"
                     f"{'Points':<9}{'Tenure(months)':<14}")
        for index, employee in enumerate(winners, start=1):
            lines.append(
                f"{index:<5}{employee['name']:<16}{employee['employee_id']:<14}"
                f"{department_of(employee['employee_id']):<6}"
                f"{employee['score']:<9}{employee['tenure']:<14}")
        return lines

    def _all_winners(self):
        winners = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    def _fairness_lines(self, employees):
        lines = ["=" * 60, "Lottery Fairness Report", "=" * 60]
        if not employees:
            lines.append("No employee data available.")
            return lines
        winners = self._all_winners()
        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        population = list(employees)
        total_employees = len(population)
        total_winners = len(winners)
        lines.append(f"Total employees: {total_employees}")
        lines.append(f"Total winning entries: {total_winners}")
        lines.append("")

        # Z-test on participation points (winners vs. overall mean)
        lines.append("[1] Participation points: Z-test (winners vs. overall mean)")
        z_result = z_test_mean(
            [w["score"] for w in winners],
            [e["score"] for e in population])
        verdicts = []
        if z_result is None:
            lines.append("  Z-test could not be computed (insufficient variation or data).")
            lines.append("  Marking: Not computed")
        else:
            lines.append(f"  Winner mean points: {z_result['sample_mean']:.2f}")
            lines.append(f"  Overall mean points: {z_result['population_mean']:.2f}")
            lines.append(f"  Z-test: Z = {z_result['z']:.4f}, p-value = {z_result['p_value']:.4f}")
            verdict = self._mark(z_result["p_value"])
            verdicts.append(verdict)
            lines.append(f"  Marking: {verdict}")
        lines.append("")

        # Chi-square test on departments (winner ratio vs. department proportion)
        lines.append("[2] Department winner ratio: Chi-square test (winner ratio vs. department proportion)")
        population_counts = Counter(department_of(e["employee_id"]) for e in population)
        winner_counts = Counter(department_of(w["employee_id"]) for w in winners)
        expected = {
            dept: total_winners * count / total_employees
            for dept, count in population_counts.items()
        }
        lines.append(f"  {'Dept':<8}{'Share':>10}{'Expected':>12}{'Observed':>12}{'Win ratio':>12}")
        for dept in sorted(population_counts):
            share = population_counts[dept] / total_employees
            observed = winner_counts.get(dept, 0)
            win_ratio = observed / total_winners
            lines.append(
                f"  {dept:<8}{share * 100:>9.2f}%{expected[dept]:>12.2f}"
                f"{observed:>12}{win_ratio * 100:>11.2f}%")
        chi_result = chi_square_test(dict(winner_counts), expected)
        if chi_result is None:
            lines.append("  Chi-square test could not be computed (fewer than two departments).")
            lines.append("  Marking: Not computed")
        else:
            lines.append(f"  Chi-square test: χ² value = {chi_result['chi2']:.4f}, "
                         f"df = {chi_result['df']}, p-value = {chi_result['p_value']:.4f}")
            verdict = self._mark(chi_result["p_value"])
            verdicts.append(verdict)
            lines.append(f"  Marking: {verdict}")
        lines.append("")

        lines.append("Overall randomness marking:")
        if not verdicts:
            lines.append("  Not enough information to assess randomness.")
        elif all(v == MARK_CONSISTENT for v in verdicts):
            lines.append(f"  {MARK_CONSISTENT}.")
        else:
            lines.append(f"  {MARK_DEVIATION}.")
        lines.append("=" * 60)
        return lines

    def _mark(self, p_value):
        """Automatic randomness marking: p > 0.05 is consistent with randomness."""
        if p_value > SIGNIFICANCE_LEVEL:
            return MARK_CONSISTENT
        return MARK_DEVIATION
