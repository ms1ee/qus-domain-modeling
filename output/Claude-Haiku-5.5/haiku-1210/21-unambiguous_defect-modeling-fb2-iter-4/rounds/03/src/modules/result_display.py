"""Result presentation, fairness report generation and TXT export."""

import os
import time
from collections import Counter
from datetime import datetime

from modules.statistical_tests import (
    ALPHA,
    chi_square_goodness_of_fit,
    mean,
    population_std,
    z_test_mean,
)
from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
# First Prize: red, Second Prize: blue, Third Prize: green, others: default color
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")
DEFAULT_COLOR = ""
REPORT_PREFIX = "fairness_report"
REPORT_EXTENSION = "txt"
NUMBER_OF_TESTS = 2
# Bonferroni correction: each of the two tests uses ALPHA / NUMBER_OF_TESTS so that the
# family-wise false-alarm rate stays at ALPHA.
PER_TEST_ALPHA = ALPHA / NUMBER_OF_TESTS
MIN_EXPECTED_COUNT = 5
DEPARTMENT_CODE_LENGTH = 2
SEPARATOR = "=" * 70
SUB_SEPARATOR = "-" * 70
NAME_COLLISION_POLL_SECONDS = 0.1
NAME_COLLISION_MAX_WAIT_SECONDS = 1.2


def _department(employee_id):
    return employee_id[:DEPARTMENT_CODE_LENGTH]


class ResultDisplay:
    """Displays draw results and fairness reports; saves them as TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """results: dict prize name -> list of employee dicts, as returned by execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print winners grouped by prize with colors (First red, Second blue, Third green)."""
        for line in self._result_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English. employees: the full employee list."""
        lines, _ = self._fairness_lines(employees)
        print("\n".join(lines))

    def generate_report_content(self, employees):
        """Return the full TXT report text (draw results and fairness report)."""
        now = datetime.now()
        lines = [
            SEPARATOR,
            "CHENG QINGDAO DISTRICT 1 LOTTERY REPORT",
            SEPARATOR,
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "",
            "DRAW RESULTS",
            SUB_SEPARATOR,
        ]
        lines.extend(self._result_lines(colored=False))
        fairness_lines, _ = self._fairness_lines(employees)
        lines.extend(fairness_lines)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a timestamped TXT file (fairness_report_YYYYMMDD_HHMMSS.txt).

        If a file with the same timestamp already exists, waits briefly (bounded)
        for the clock to advance; if the name is still taken, the file is
        overwritten so the name keeps the required format. Returns the file path.
        """
        content = self.generate_report_content(employees)
        directory = FileUtils.DEFAULT_OUTPUT_DIR
        filename = self._file_utils.build_timestamped_filename(REPORT_PREFIX, REPORT_EXTENSION)
        deadline = time.monotonic() + NAME_COLLISION_MAX_WAIT_SECONDS
        while os.path.exists(os.path.join(directory, filename)) and time.monotonic() < deadline:
            time.sleep(NAME_COLLISION_POLL_SECONDS)
            filename = self._file_utils.build_timestamped_filename(REPORT_PREFIX, REPORT_EXTENSION)
        return self._file_utils.write_text(directory, filename, content)

    # ------------------------------------------------------------ internals
    def _unique_winners(self):
        seen = set()
        winners = []
        for group in self._results.values():
            for employee in group:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    winners.append(employee)
        return winners

    def _result_lines(self, colored):
        if not self._results:
            return ["No draw results available."]
        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if position < len(PRIZE_COLORS) else DEFAULT_COLOR
            group = [f"[{prize_name}] - {len(winners)} winner(s)"]
            if not winners:
                group.append("  No winners (draw terminated or insufficient candidates).")
            for index, winner in enumerate(winners, start=1):
                group.append(
                    f"  {index:>2}. Name: {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {_department(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months"
                )
            if colored and color:
                group = [color + line + ANSI_RESET for line in group]
            lines.extend(group)
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        """Build the fairness report lines. Returns (lines, reasonable) where
        reasonable is True (PASS), False (FAIL), or None when data is insufficient."""
        lines = [SEPARATOR, "FAIRNESS REPORT", SEPARATOR]
        winners = self._unique_winners()
        if not employees or not winners:
            lines.append("Insufficient data: an employee list and at least one winner are required.")
            return lines, None

        total = len(employees)
        all_points = [e["score"] for e in employees]
        overall_mean = mean(all_points)
        overall_std = population_std(all_points)
        winner_points = [w["score"] for w in winners]
        winners_mean = mean(winner_points)

        lines.append(
            f"Employees: {total} | Winners: {len(winners)} | "
            f"Significance level: {ALPHA} (Bonferroni-adjusted per test: {PER_TEST_ALPHA})"
        )
        lines.append("")
        lines.append("Test 1 - Participation points: winners vs. overall mean (Z-test)")
        lines.append(f"  Overall mean points: {overall_mean:.2f} (population std: {overall_std:.4f})")
        lines.append(f"  Winners' mean points: {winners_mean:.2f}")

        verdicts = []
        z_result = z_test_mean(winner_points, overall_mean, overall_std)
        if z_result is None:
            lines.append("  Not computable: no winners data.")
        else:
            passed = z_result.p_value >= PER_TEST_ALPHA
            verdicts.append(passed)
            lines.append(
                f"  {z_result.name}: z = {z_result.statistic:.4f}, "
                f"p-value = {z_result.p_value:.4f}"
            )
            lines.append(
                "  Conclusion: " + ("no significant deviation from the overall mean"
                                     if passed else "significant deviation detected")
            )
        lines.append("")

        lines.append("Test 2 - Department distribution: winners vs. department proportions (Chi-squared test)")
        headcount = Counter(_department(e["employee_id"]) for e in employees)
        winner_counts = Counter(_department(w["employee_id"]) for w in winners)
        expected_props = {code: headcount[code] / total for code in headcount}
        observed = {code: winner_counts.get(code, 0) for code in headcount}
        for code in sorted(headcount):
            lines.append(
                f"  Dept {code}: headcount {headcount[code]} ({headcount[code] / total:.2%}) | "
                f"winners {observed[code]} ({observed[code] / len(winners):.2%})"
            )
        chi_test = chi_square_goodness_of_fit(observed, expected_props)
        if chi_test is None:
            lines.append("  Not computable: at least 2 departments are required.")
        else:
            passed = chi_test.p_value >= PER_TEST_ALPHA
            verdicts.append(passed)
            lines.append(
                f"  {chi_test.name}: chi2 = {chi_test.statistic:.4f}, "
                f"df = {chi_test.df}, p-value = {chi_test.p_value:.4f}"
            )
            min_expected = min(len(winners) * p for p in expected_props.values())
            if min_expected < MIN_EXPECTED_COUNT:
                lines.append(
                    f"  Note: some expected counts are below {MIN_EXPECTED_COUNT}; "
                    "the chi-squared approximation may be less accurate."
                )
            lines.append(
                "  Conclusion: " + ("winner distribution matches department proportions"
                                     if passed else "winner distribution deviates from department proportions")
            )
        lines.append("")

        if not verdicts:
            lines.append("RESULT: INSUFFICIENT DATA - the fairness of this draw cannot be evaluated.")
            reasonable = None
        elif all(verdicts):
            lines.append("RESULT: PASS (REASONABLE) - the draw results are consistent with the expected random distribution.")
            reasonable = True
        else:
            lines.append("RESULT: FAIL (NOT REASONABLE) - a statistically significant deviation was detected; review is recommended.")
            reasonable = False
        return lines, reasonable
