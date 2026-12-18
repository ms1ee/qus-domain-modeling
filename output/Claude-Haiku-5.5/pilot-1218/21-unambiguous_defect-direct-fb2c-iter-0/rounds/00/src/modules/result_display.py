"""Presentation of lottery results and the fairness verification report."""
import datetime
from collections import Counter

from modules.employee_manager import get_department
from modules.statistics_utils import (
    chi_square_goodness_of_fit,
    mean,
    one_sample_t_test,
)
from utils.file_utils import FileUtils

ALPHA = 0.05
RESET_COLOR = "\033[0m"
# Position-based colors: First Prize red, Second Prize blue, Third Prize green.
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]
REPORT_PREFIX = "lottery_report"
REPORT_DIRECTORY = "output"


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store results returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def has_results(self):
        return bool(self._results)

    # --------------------------------------------------------------- results
    def display_results(self, use_color=True):
        """Print winners grouped by prize, with colors per prize rank."""
        print("\n".join(self._results_lines(use_color=use_color)))

    def _results_lines(self, use_color):
        if not self._results:
            return ["No draw results available."]
        lines = ["=== Lottery Results ==="]
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = ""
            if use_color and position < len(PRIZE_COLORS):
                color = PRIZE_COLORS[position]
            reset = RESET_COLOR if color else ""
            lines.append("")
            lines.append("{}[{}] ({} winner(s)){}".format(color, prize_name, len(winners), reset))
            if not winners:
                lines.append("{}  No winners (draw terminated or no candidates).{}".format(color, reset))
                continue
            lines.append("{}  {:<5}{:<14}{:<14}{:<8}{:<10}{:<18}{}".format(
                color, "No.", "Name", "Employee ID", "Dept", "Points", "Tenure(months)", reset))
            for index, employee in enumerate(winners, start=1):
                lines.append("{}  {:<5}{:<14}{:<14}{:<8}{:<10}{:<18}{}".format(
                    color,
                    index,
                    employee["name"],
                    employee["employee_id"],
                    get_department(employee["employee_id"]),
                    employee["score"],
                    employee["tenure"],
                    reset,
                ))
        return lines

    # ------------------------------------------------------------- fairness
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for employee in winners:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    unique.append(employee)
        return unique

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return lines
        winners = self._unique_winners()
        if not winners:
            lines.append("No winners recorded; fairness tests cannot be performed.")
            return lines

        lines.append("Total employees: {}; unique winners: {}".format(len(employees), len(winners)))
        test_results = []

        # Test 1: participation points, winners vs. overall mean (one-sample t-test).
        overall_scores = [e["score"] for e in employees]
        winner_scores = [w["score"] for w in winners]
        overall_mean = mean(overall_scores)
        winners_mean = mean(winner_scores)
        lines.append("")
        lines.append("[Test 1] Participation points: winners' mean vs. overall mean "
                     "(one-sample t-test, alpha = {})".format(ALPHA))
        lines.append("  Overall mean points: {:.4f}".format(overall_mean))
        lines.append("  Winners' mean points: {:.4f}".format(winners_mean))
        if len(winner_scores) < 2:
            lines.append("  Not evaluated: at least 2 unique winners are required.")
        else:
            t_stat, df, p_value = one_sample_t_test(winner_scores, overall_mean)
            passed = p_value >= ALPHA
            test_results.append(passed)
            lines.append("  t = {:.4f}, df = {}, p-value = {:.4f}".format(t_stat, df, p_value))
            lines.append("  Result: {}".format(
                "PASS (no significant deviation from the overall mean)" if passed
                else "FAIL (significant deviation from the overall mean)"))

        # Test 2: department-wise winner ratios vs. department proportions (chi-square).
        dept_total = Counter(get_department(e["employee_id"]) for e in employees)
        dept_won = Counter(get_department(w["employee_id"]) for w in winners)
        total_employees = len(employees)
        total_winners = len(winners)
        lines.append("")
        lines.append("[Test 2] Department winner ratio vs. department proportion "
                     "(chi-square goodness-of-fit, alpha = {})".format(ALPHA))
        lines.append("  {:<8}{:>14}{:>16}{:>10}{:>16}".format(
            "Dept", "Headcount %", "Winners %", "Winners", "Expected"))
        observed = []
        expected = []
        small_expected = False
        for dept in sorted(dept_total):
            share = dept_total[dept] / total_employees
            obs = dept_won.get(dept, 0)
            exp = total_winners * share
            observed.append(obs)
            expected.append(exp)
            if exp < 5:
                small_expected = True
            lines.append("  {:<8}{:>13.2f}%{:>15.2f}%{:>10}{:>16.2f}".format(
                dept, share * 100, obs / total_winners * 100, obs, exp))
        if len(dept_total) < 2:
            lines.append("  Not evaluated: at least 2 departments are required.")
        else:
            chi2, df, p_value = chi_square_goodness_of_fit(observed, expected)
            passed = p_value >= ALPHA
            test_results.append(passed)
            lines.append("  chi2 = {:.4f}, df = {}, p-value = {:.4f}".format(chi2, df, p_value))
            if small_expected:
                lines.append("  Note: some expected counts are below 5; the test is approximate.")
            lines.append("  Result: {}".format(
                "PASS (winner distribution consistent with headcount proportions)" if passed
                else "FAIL (winner distribution deviates from headcount proportions)"))

        # Verdict
        lines.append("")
        if not test_results:
            lines.append("VERDICT: INSUFFICIENT DATA - no statistical test could be evaluated.")
        elif all(test_results):
            lines.append("VERDICT: REASONABLE - no statistically significant deviation detected.")
        else:
            lines.append("VERDICT: ATTENTION REQUIRED - a statistically significant deviation was detected.")
        lines.append("Note: prizes weighted by points or tenure are expected to favour employees with "
                     "higher values; Test 1 measures deviation from the overall mean as specified.")
        return lines

    # ------------------------------------------------------------ report/save
    def generate_report_content(self, employees):
        """Full text of the TXT report: draw results followed by the fairness report."""
        header = [
            "Cheng Qingdao District 1 Lottery Report",
            "Generated at: {}".format(datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            "Total employees: {}".format(len(employees) if employees else 0),
            "",
        ]
        body = self._results_lines(use_color=False) + [""] + self._fairness_lines(employees)
        return "\n".join(header + body) + "\n"

    def save_report(self, employees):
        """Save the TXT report with a timestamped file name; returns the file path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped(REPORT_DIRECTORY, REPORT_PREFIX, content)
