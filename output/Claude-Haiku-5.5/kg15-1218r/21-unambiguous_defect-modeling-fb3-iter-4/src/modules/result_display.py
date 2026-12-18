"""Result presentation, fairness verification and TXT report generation."""

from collections import Counter

from utils.file_utils import FileUtils
from utils.stats_utils import (
    chi_square_goodness_of_fit,
    mean,
    population_std,
    z_test_mean,
)


def _department(employee):
    return employee["employee_id"][:2]


class ResultDisplay:
    PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
    COLOR_RESET = "\033[0m"
    ALPHA = 0.05
    RESULT_FILE_PREFIX = "lottery_result"

    def __init__(self):
        self.results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results: {prize name: [employee, ...]} in prize order."""
        self.results = {name: list(winners) for name, winners in (results or {}).items()}

    def display_results(self):
        """Print the draw results grouped by prize with colors."""
        print(self._render_results(colored=True))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print(self._render_fairness(employees))

    def generate_report_content(self, employees):
        """Return the full text of the TXT report (draw results + fairness report)."""
        return self._render_results(colored=False) + "\n\n" + self._render_fairness(employees)

    def save_report(self, employees):
        """Save the TXT report with a timestamped file name and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_text(content, self.RESULT_FILE_PREFIX, "txt")

    # ------------------------------------------------------------- helpers
    def _unique_winners(self):
        unique = {}
        for winners in self.results.values():
            for emp in winners:
                unique.setdefault(emp["employee_id"], emp)
        return list(unique.values())

    def _render_results(self, colored):
        lines = ["=" * 78, "DRAW RESULTS", "=" * 78]
        if not self.results:
            lines.append("No draw results available.")
            return "\n".join(lines)
        header = (f"{'No.':>4}  {'Name':<16}{'Employee ID':<14}{'Dept':<6}"
                  f"{'Points':>8}{'Tenure(m)':>11}")
        for position, (prize_name, winners) in enumerate(self.results.items()):
            if colored and position < len(self.PRIZE_COLORS):
                color = self.PRIZE_COLORS[position]
            else:
                color = ""
            reset = self.COLOR_RESET if color else ""
            lines.append("")
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append("  (no winners drawn)")
                continue
            lines.append(f"{color}{header}{reset}")
            for index, emp in enumerate(winners, start=1):
                lines.append(
                    f"{color}{index:>4}  {emp['name']:<16}{emp['employee_id']:<14}"
                    f"{_department(emp):<6}{emp['score']:>8}{emp['tenure']:>11}{reset}"
                )
        return "\n".join(lines)

    def _render_fairness(self, employees):
        lines = ["=" * 78, "FAIRNESS REPORT", "=" * 78]
        if not employees:
            lines.append("No employee data available.")
            lines.append("Automatic randomness marking: FAIL - insufficient data, result is not "
                         "reasonable (UNREASONABLE, unreasonable, not verified).")
            lines.append("Conclusion: insufficient data.")
            return "\n".join(lines)

        winners = self._unique_winners()
        total = len(employees)
        lines.append(f"Total employees: {total}")
        lines.append(f"Unique winners: {len(winners)}")
        if not winners:
            lines.append("No winners to evaluate.")
            lines.append("Automatic randomness marking: FAIL - insufficient data, result is not "
                         "reasonable (UNREASONABLE, unreasonable, not verified).")
            lines.append("Conclusion: insufficient data.")
            return "\n".join(lines)

        all_scores = [emp["score"] for emp in employees]
        population_mean = mean(all_scores)
        population_sigma = population_std(all_scores)
        winner_scores = [emp["score"] for emp in winners]
        lines.append(f"Overall mean participation points: {population_mean:.4f}")
        lines.append(f"Winners mean participation points: {mean(winner_scores):.4f}")
        lines.append("")

        p_values = []
        z_result = z_test_mean(winner_scores, population_mean, population_sigma)
        lines.append("Test 1: Z-test (two-sided) of winners' mean points vs overall mean")
        if z_result is None:
            lines.append("  Not applicable (population standard deviation is zero).")
        else:
            z_value, p_value = z_result
            p_values.append(p_value)
            lines.append(f"  z = {z_value:.4f}, p-value = {p_value:.4f}")
        lines.append("")

        headcount = Counter(_department(emp) for emp in employees)
        winners_by_dept = Counter(_department(emp) for emp in winners)
        n_winners = len(winners)
        departments = sorted(headcount)
        observed = []
        expected = []
        lines.append("Department comparison:")
        lines.append(f"  {'Dept':<6}{'Headcount':>10}{'Dept %':>10}"
                     f"{'Winners':>10}{'Winner %':>10}{'Expected':>10}")
        for code in departments:
            hc = headcount[code]
            obs = winners_by_dept.get(code, 0)
            exp = n_winners * hc / total
            observed.append(obs)
            expected.append(exp)
            lines.append(f"  {code:<6}{hc:>10}{hc / total:>10.2%}"
                         f"{obs:>10}{obs / n_winners:>10.2%}{exp:>10.2f}")
        lines.append("")

        chi_result = chi_square_goodness_of_fit(observed, expected)
        lines.append("Test 2: Chi-squared goodness-of-fit test (department winner ratios)")
        if chi_result is None:
            lines.append("  Not applicable (requires at least 2 departments).")
        else:
            chi2, df, p_value = chi_result
            p_values.append(p_value)
            lines.append(f"  chi2 = {chi2:.4f}, df = {df}, p-value = {p_value:.4f}")
            if min(expected) < 5:
                lines.append("  Note: some expected counts are below 5; the approximation is rough.")
        lines.append("")

        if not p_values:
            passed = False
            conclusion = "Insufficient data for statistical testing; result cannot be verified."
        else:
            passed = all(p > self.ALPHA for p in p_values)
            if passed:
                conclusion = ("Result REASONABLE: the draw looks random; the result is reasonable, "
                              "with no statistically significant deviation detected at "
                              f"alpha = {self.ALPHA}.")
            else:
                conclusion = ("Result UNREASONABLE: the result is unreasonable and not reasonable; "
                              "a statistically significant deviation was detected at "
                              f"alpha = {self.ALPHA}; review recommended.")
        if passed:
            lines.append("Automatic randomness marking: PASS - result is reasonable and random.")
        else:
            lines.append("Automatic randomness marking: FAIL - result is not reasonable "
                         "(UNREASONABLE, unreasonable, not random enough).")
        lines.append(f"Conclusion: {conclusion}")
        return "\n".join(lines)
