"""Result presentation and fairness verification."""

import math
from collections import Counter
from datetime import datetime
from statistics import mean, pstdev

from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # First: red, Second: blue, Third: green
SIGNIFICANCE_LEVEL = 0.05
CONCLUSION_RANDOM = "Statistically consistent with randomness"
CONCLUSION_DEVIATION = "Deviation from randomness detected (p <= 0.05)"
CONCLUSION_NOT_TESTABLE = "Not testable with the available data"


def normal_two_sided_p(z_value):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def _gammainc_upper_regularized(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x), then Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        return 1.0 - total * math.exp(log_prefix)
    # Continued fraction (modified Lentz) for Q(a, x).
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return math.exp(log_prefix) * h


def chi_square_sf(statistic, degrees_of_freedom):
    """Survival function (p-value) of the chi-square distribution."""
    if degrees_of_freedom <= 0:
        return None
    return _gammainc_upper_regularized(degrees_of_freedom / 2.0, statistic / 2.0)


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._results = {}

    def set_results(self, results):
        """Store results returned by LotteryEngine.execute_lottery (order preserved)."""
        if not results:
            self._results = {}
        else:
            self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self):
        """Print the draw results grouped by prize with colors."""
        for line in self._result_lines(use_color=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full text content of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            "Generated at: {}".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_text_with_timestamp(content)

    # ----- Results section -----

    def _result_lines(self, use_color):
        if not self._results:
            return ["No draw results available. Please run the lottery first."]

        header = "{:<8}{:<16}{:<14}{:<12}{:<10}{:<18}".format(
            "Index", "Name", "Employee ID", "Department", "Points", "Tenure(months)")
        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if use_color and position < len(PRIZE_COLORS) else ""
            reset = ANSI_RESET if color else ""
            lines.append("{}=== {} ({} winner(s)) ==={}".format(color, prize_name, len(winners), reset))
            if not winners:
                lines.append("{}  No winners.{}".format(color, reset))
            else:
                lines.append("{}{}{}".format(color, header, reset))
                for index, employee in enumerate(winners, start=1):
                    row = "{:<8}{:<16}{:<14}{:<12}{:<10}{:<18}".format(
                        index,
                        str(employee["name"]),
                        str(employee["employee_id"]),
                        FileUtils.department_of(employee["employee_id"]),
                        employee["score"],
                        employee["tenure"])
                    lines.append("{}{}{}".format(color, row, reset))
            lines.append("")
        return lines

    # ----- Fairness section -----

    def _unique_winners(self):
        seen = set()
        winners = []
        for prize_winners in self._results.values():
            for employee in prize_winners:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    winners.append(employee)
        return winners

    @staticmethod
    def _conclusion(p_value):
        if p_value is None:
            return CONCLUSION_NOT_TESTABLE
        if p_value > SIGNIFICANCE_LEVEL:
            return CONCLUSION_RANDOM
        return CONCLUSION_DEVIATION

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ===", "Total employees: {}".format(len(employees))]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._unique_winners()
        lines.append("Unique winners: {}".format(len(winners)))
        if not winners:
            lines.append("No winners to evaluate. Fairness tests skipped.")
            return lines

        # Test 1: Z-test on participation points.
        all_scores = [employee["score"] for employee in employees]
        overall_mean = mean(all_scores)
        sigma = pstdev(all_scores)
        winner_mean = mean(employee["score"] for employee in winners)

        lines.append("")
        lines.append("[Test 1] Z-test: participation points of winners vs. overall mean")
        lines.append("  Overall mean points: {:.4f}".format(overall_mean))
        lines.append("  Winners' mean points: {:.4f}".format(winner_mean))
        if sigma == 0:
            p_z = None
            lines.append("  Z statistic: N/A (no variance in participation points)")
            lines.append("  p-value: N/A")
        else:
            z_value = (winner_mean - overall_mean) / (sigma / math.sqrt(len(winners)))
            p_z = normal_two_sided_p(z_value)
            lines.append("  Z statistic: {:.4f}".format(z_value))
            lines.append("  p-value: {:.4f}".format(p_z))
        lines.append("  Conclusion: {}".format(self._conclusion(p_z)))

        # Test 2: Chi-square test on department representation.
        total_count = len(employees)
        winner_count = len(winners)
        dept_totals = Counter(FileUtils.department_of(e["employee_id"]) for e in employees)
        dept_wins = Counter(FileUtils.department_of(e["employee_id"]) for e in winners)

        chi_square = 0.0
        breakdown = []
        for dept in sorted(dept_totals):
            headcount = dept_totals[dept]
            expected = winner_count * headcount / total_count
            observed = dept_wins.get(dept, 0)
            chi_square += (observed - expected) ** 2 / expected
            breakdown.append((dept, headcount, headcount / total_count,
                              observed, observed / winner_count))

        degrees = len(dept_totals) - 1
        p_chi = chi_square_sf(chi_square, degrees)

        lines.append("")
        lines.append("[Test 2] Chi-square test: department winner ratios vs. department proportions")
        lines.append("  Chi-square (χ²) statistic: {:.4f}".format(chi_square))
        lines.append("  Degrees of freedom: {}".format(degrees))
        if p_chi is None:
            lines.append("  p-value: N/A (only one department)")
        else:
            lines.append("  p-value: {:.4f}".format(p_chi))
        lines.append("  Conclusion: {}".format(self._conclusion(p_chi)))

        lines.append("  Department breakdown:")
        lines.append("  {:<8}{:<12}{:<16}{:<10}{:<14}".format(
            "Dept", "Headcount", "Dept ratio", "Winners", "Winner ratio"))
        for dept, headcount, dept_ratio, observed, winner_ratio in breakdown:
            lines.append("  {:<8}{:<12}{:<16}{:<10}{:<14}".format(
                dept, headcount, "{:.2%}".format(dept_ratio),
                observed, "{:.2%}".format(winner_ratio)))
        return lines
