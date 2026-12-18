"""Result presentation, fairness report generation and TXT export."""

import datetime
import math

from modules.employee_manager import get_department
from modules.statistics_tests import chi_square_test
from utils.file_utils import FileUtils

# Significance level for the randomness verdict (1% to avoid false alarms on fair draws)
ALPHA = 0.01
# Expected winner count below which departments are pooled for the chi-square test
MIN_EXPECTED_COUNT = 5
RESULT_FILE_PREFIX = "lottery_result"
RESET_COLOR = "\033[0m"
PRIZE_COLORS = ("\033[91m", "\033[94m", "\033[92m")  # red, blue, green
DEFAULT_COLOR = ""
POOLED_LABEL = "Other (pooled)"


def _finite_population_mean_test(winner_scores, population_scores):
    """One-sample z-test of winners' mean vs overall mean.

    Winners are drawn without replacement from a finite population, so the
    variance of the sample mean is multiplied by the finite-population
    correction (N - n) / (N - 1).
    """
    n = len(winner_scores)
    population_size = len(population_scores)
    if n < 2 or population_size < 2:
        return None
    population_mean = sum(population_scores) / population_size
    population_var = sum((v - population_mean) ** 2 for v in population_scores) / population_size
    sample_mean = sum(winner_scores) / n
    fpc = max(0.0, (population_size - n) / (population_size - 1))
    variance_of_mean = population_var / n * fpc
    if variance_of_mean <= 0:
        z_value = 0.0 if math.isclose(sample_mean, population_mean) else math.inf
    else:
        z_value = (sample_mean - population_mean) / math.sqrt(variance_of_mean)
    if math.isinf(z_value):
        p_value = 0.0
    else:
        p_value = math.erfc(abs(z_value) / math.sqrt(2.0))
    return {
        "sample_mean": sample_mean,
        "population_mean": population_mean,
        "z": z_value,
        "p_value": p_value,
        "n": n,
    }


class ResultDisplay:
    """Displays draw results and generates the fairness/randomness report."""

    def __init__(self, file_utils=None):
        self._results = {}
        self._file_utils = file_utils if file_utils is not None else FileUtils()

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print winners grouped by prize with colors per prize position."""
        if not self._results:
            print("No draw results available.")
            return
        for position, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if position < len(PRIZE_COLORS) else DEFAULT_COLOR
            reset = RESET_COLOR if color else ""
            print(f"{color}=== {name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners){reset}")
            for index, employee in enumerate(winners, start=1):
                print(
                    f"{color}  {index}. {employee['name']} | ID: {employee['employee_id']} | "
                    f"Dept: {get_department(employee['employee_id'])} | "
                    f"Points: {employee['score']} | Tenure: {employee['tenure']} months{reset}"
                )
            print()

    def display_fairness_report(self, employees):
        """Print the fairness/randomness report in English."""
        print("\n".join(self._fairness_section(employees)))

    def generate_report_content(self, employees):
        """Return the full TXT report content."""
        lines = [
            "Cheng Qingdao District 1 Lottery Result Report",
            f"Generated at: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees in list: {len(employees)}",
            "",
            "=== Draw Results ===",
        ]
        if not self._results:
            lines.append("No draw results available.")
        for position, (name, winners) in enumerate(self._results.items(), start=1):
            lines.append(f"[{position}] {name} ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners)")
            for index, employee in enumerate(winners, start=1):
                lines.append(
                    f"  {index}. {employee['name']} | ID: {employee['employee_id']} | "
                    f"Dept: {get_department(employee['employee_id'])} | "
                    f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
                )
        lines.append("")
        lines.extend(self._fairness_section(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the results and fairness report as a timestamped TXT file; return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped_text(RESULT_FILE_PREFIX, content)

    def _all_winner_records(self):
        records = []
        for winners in self._results.values():
            records.extend(winners)
        return records

    def _fairness_section(self, employees):
        lines = ["=== Fairness Report (Randomness Check) ==="]
        if not employees:
            lines.append("No employee data available for fairness analysis.")
            return lines
        winners = self._all_winner_records()
        if not winners:
            lines.append("No winners recorded; fairness analysis skipped.")
            return lines

        # Test 1: mean participation points of winners vs overall mean
        population_scores = [employee["score"] for employee in employees]
        winner_scores = [winner["score"] for winner in winners]
        mean_result = _finite_population_mean_test(winner_scores, population_scores)
        mean_significant = False
        lines.append("1. Participation points: winners vs overall (z-test with finite-population correction)")
        if mean_result is None:
            lines.append("   Not enough winners for this test.")
        else:
            mean_significant = mean_result["p_value"] < ALPHA
            lines.append(f"   Overall mean points: {mean_result['population_mean']:.2f}")
            lines.append(f"   Winners' mean points: {mean_result['sample_mean']:.2f} (n={mean_result['n']})")
            lines.append(f"   z = {mean_result['z']:.4f}, p-value = {mean_result['p_value']:.4f}")
            lines.append(
                "   Result: significant deviation from overall mean"
                if mean_significant
                else "   Result: no significant deviation from overall mean"
            )

        # Test 2: department-wise winner ratios vs department proportions
        department_counts = {}
        for employee in employees:
            dept = get_department(employee["employee_id"])
            department_counts[dept] = department_counts.get(dept, 0) + 1
        total_employees = len(employees)
        expected_proportions = {
            dept: count / total_employees for dept, count in department_counts.items()
        }
        observed = {}
        for winner in winners:
            dept = get_department(winner["employee_id"])
            observed[dept] = observed.get(dept, 0) + 1

        # Pool departments whose expected winner count is too small for the chi-square approximation
        total_winners = len(winners)
        pooled_observed = {}
        pooled_expected = {}
        other_observed = 0
        other_expected = 0.0
        pooled_any = False
        for dept, proportion in expected_proportions.items():
            if total_winners * proportion < MIN_EXPECTED_COUNT:
                other_observed += observed.get(dept, 0)
                other_expected += proportion
                pooled_any = True
            else:
                pooled_observed[dept] = observed.get(dept, 0)
                pooled_expected[dept] = proportion
        if other_expected > 0:
            pooled_observed[POOLED_LABEL] = other_observed
            pooled_expected[POOLED_LABEL] = other_expected

        chi_result = chi_square_test(pooled_observed, pooled_expected)
        chi_significant = False
        lines.append("2. Department winner ratios vs department proportions (chi-square goodness-of-fit)")
        if chi_result is None:
            lines.append("   Not enough departments or winners for this test.")
        else:
            chi_significant = chi_result["p_value"] < ALPHA
            lines.append(f"   chi2 = {chi_result['chi2']:.4f}, df = {chi_result['df']}, "
                         f"p-value = {chi_result['p_value']:.4f}")
            if pooled_any:
                lines.append(f"   Note: departments with expected winners below {MIN_EXPECTED_COUNT} "
                             "were pooled into one category.")
            lines.append(
                "   Result: winner distribution differs significantly from department proportions"
                if chi_significant
                else "   Result: winner distribution is consistent with department proportions"
            )
        for dept in sorted(expected_proportions):
            winner_count = observed.get(dept, 0)
            lines.append(
                f"   Dept {dept}: winners {winner_count / total_winners * 100:.2f}% "
                f"vs headcount {expected_proportions[dept] * 100:.2f}%"
            )

        lines.append("Note: points- or tenure-based weighting intentionally favours higher values, "
                     "so deviations are expected for those prizes.")
        if mean_significant or chi_significant:
            lines.append("Marking: UNREASONABLE (FAIL) - the result deviates from the expected "
                         "distribution; please review the weighting rules and draw records.")
        else:
            lines.append("Marking: REASONABLE (PASS) - the result looks reasonable and passes "
                         "the randomness check.")
        return lines
