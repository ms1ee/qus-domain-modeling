"""Result presentation, fairness testing, automatic randomness marking and TXT export."""

import math
import os
import statistics
import time
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_sf

RESET_COLOR = "\033[0m"
# First Prize: red, Second Prize: blue, Third Prize: green, others: default.
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]


def _department_of(employee_id):
    return employee_id[:2]


class ResultDisplay:
    """Displays draw results, evaluates fairness, marks randomness and saves reports."""

    # 0.01 keeps the false-alarm rate of the combined two-test mark low for fair draws,
    # while clearly biased draws still fail.
    SIGNIFICANCE_LEVEL = 0.01
    REPORT_TITLE = "Cheng Qingdao District 1 Lottery Report"
    RESULT_FILE_PREFIX = "lottery_result"
    TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"
    TOTAL_STATISTICAL_TESTS = 2

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.results = {}
        self.last_report_path = None

    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    # ----- Terminal display -----------------------------------------------

    def display_results(self):
        if not self.results:
            print("No draw results available.")
            return
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            print(f"\n{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners drawn){reset}")
                continue
            print(f"{color}{'No.':>4}  {'Name':<12}  {'Employee ID':<12}  {'Dept':<5}  "
                  f"{'Points':>7}  {'Tenure(m)':>9}{reset}")
            for number, winner in enumerate(winners, start=1):
                print(
                    f"{color}{number:>4}  {winner['name']:<12}  {winner['employee_id']:<12}  "
                    f"{_department_of(winner['employee_id']):<5}  {winner['score']:>7}  "
                    f"{winner['tenure']:>9}{reset}"
                )

    def display_fairness_report(self, employees):
        print("\n" + "\n".join(self._fairness_section(employees)))

    # ----- Fairness evaluation and automatic marking ----------------------

    def evaluate_fairness(self, employees):
        """Run the statistical tests, mark randomness automatically and return a dict.

        Test 1: Z-test comparing the winners' mean participation points with the
                overall mean (population standard deviation, normal approximation).
        Test 2: Chi-squared goodness-of-fit test comparing department winner
                counts with department headcount proportions.
        Automatic marking: PASS (reasonable) only if the draw has winners and both
        tests are not significant at the significance level; otherwise FAIL (unreasonable).
        """
        if not employees:
            raise ValueError("No employees available for fairness evaluation.")
        winners = [w for group in self.results.values() for w in group]
        alpha = self.SIGNIFICANCE_LEVEL

        population_scores = [float(e["score"]) for e in employees]
        overall_mean = statistics.fmean(population_scores)
        overall_sigma = statistics.pstdev(population_scores)
        winner_scores = [float(w["score"]) for w in winners]
        n = len(winner_scores)

        # Test 1: Z-test on winners' mean participation points.
        z_note = ""
        winner_mean = None
        z_stat = 0.0
        if n == 0:
            p_z = 1.0
            z_note = "No winners drawn; test not evaluable."
        else:
            winner_mean = statistics.fmean(winner_scores)
            if overall_sigma == 0:
                if winner_mean == overall_mean:
                    z_stat, p_z = 0.0, 1.0
                else:
                    z_stat, p_z = math.inf, 0.0
                    z_note = "Zero variance in population; mean differs from overall mean."
            else:
                z_stat = (winner_mean - overall_mean) / (overall_sigma / math.sqrt(n))
                p_z = math.erfc(abs(z_stat) / math.sqrt(2.0))
            if n < 30:
                z_note = (z_note + " " if z_note else "") + \
                    "Sample below 30 winners; normal approximation is approximate."

        # Test 2: Chi-squared goodness-of-fit on department winner counts.
        total_headcount = len(employees)
        dept_headcount = Counter(_department_of(e["employee_id"]) for e in employees)
        dept_wins = Counter(_department_of(w["employee_id"]) for w in winners)
        total_wins = len(winners)
        rows = []
        chi_stat = 0.0
        small_expected = []
        for code in sorted(dept_headcount):
            headcount = dept_headcount[code]
            proportion = headcount / total_headcount
            observed = dept_wins.get(code, 0)
            if total_wins > 0:
                expected = total_wins * proportion
                chi_stat += (observed - expected) ** 2 / expected
                if expected < 5:
                    small_expected.append(code)
            winner_ratio = observed / total_wins if total_wins else 0.0
            rows.append({
                "code": code,
                "headcount": headcount,
                "proportion": proportion,
                "winners": observed,
                "winner_ratio": winner_ratio,
            })
        chi_df = len(dept_headcount) - 1
        chi_note = ""
        if total_wins == 0 or chi_df < 1:
            p_chi = 1.0
            chi_note = "Not evaluable (no winners or only one department)."
        else:
            p_chi = chi_square_sf(chi_stat, chi_df)
            if small_expected:
                chi_note = ("Expected count below 5 for department(s) "
                            + ", ".join(small_expected)
                            + "; chi-squared approximation is approximate.")

        # Automatic randomness marking.
        tests_passed = int(p_z >= alpha) + int(p_chi >= alpha)
        reasonable = total_wins > 0 and tests_passed == self.TOTAL_STATISTICAL_TESTS
        mark = "PASS" if reasonable else "FAIL"
        verdict = "Reasonable" if reasonable else "Unreasonable"
        randomness = "Random" if reasonable else "Not random"
        mark_text = (f"{mark} - {tests_passed}/{self.TOTAL_STATISTICAL_TESTS} statistical tests "
                     f"passed; result is {verdict} ({randomness}).")

        if total_wins == 0:
            conclusion = "NOT EVALUATED: no winners were drawn."
        elif reasonable:
            conclusion = ("REASONABLE: no statistically significant deviation was found in either "
                          "the participation-point mean or the department distribution.")
        else:
            failed = []
            if p_z < alpha:
                failed.append("participation-point mean")
            if p_chi < alpha:
                failed.append("department distribution")
            conclusion = ("UNREASONABLE / REVIEW RECOMMENDED: statistically significant deviation "
                          "detected in " + " and ".join(failed) + ". Note that score- or tenure-weighted "
                          "prizes are designed to favour higher values, so such deviations "
                          "may be expected by design.")

        return {
            "winner_count": total_wins,
            "overall_mean": overall_mean,
            "winner_mean": winner_mean,
            "z_statistic": z_stat,
            "z_p_value": p_z,
            "z_note": z_note,
            "chi_statistic": chi_stat,
            "chi_df": chi_df,
            "chi_p_value": p_chi,
            "chi_note": chi_note,
            "departments": rows,
            "significance_level": alpha,
            "tests_passed": tests_passed,
            "total_tests": self.TOTAL_STATISTICAL_TESTS,
            "mark": mark,
            "reasonable": reasonable,
            "randomness_mark": mark_text,
            "conclusion": conclusion,
        }

    def _fairness_section(self, employees):
        report = self.evaluate_fairness(employees)
        alpha = report["significance_level"]
        lines = [
            "========== Fairness Report ==========",
            f"Winner draws evaluated: {report['winner_count']}",
            "",
            "Test 1: Z-test (winners' mean participation points vs overall mean)",
        ]
        if report["winner_mean"] is None:
            lines.append("  Winners' mean points: N/A")
        else:
            lines.append(f"  Overall mean points: {report['overall_mean']:.4f}")
            lines.append(f"  Winners' mean points: {report['winner_mean']:.4f}")
        lines += [
            f"  Z statistic: {report['z_statistic']:.4f}",
            f"  p-value (two-tailed): {report['z_p_value']:.4f}",
            f"  Significance level: {alpha:.2f}",
        ]
        if report["z_note"]:
            lines.append(f"  Note: {report['z_note']}")
        lines += [
            "",
            "Test 2: Chi-squared test (department winner ratio vs headcount proportion)",
            f"  {'Dept':<6}{'Headcount':>10}{'Proportion':>12}{'Winners':>9}{'Win ratio':>11}",
        ]
        for row in report["departments"]:
            lines.append(
                f"  {row['code']:<6}{row['headcount']:>10}{row['proportion']:>12.2%}"
                f"{row['winners']:>9}{row['winner_ratio']:>11.2%}"
            )
        lines += [
            f"  Chi-squared statistic: {report['chi_statistic']:.4f}",
            f"  Degrees of freedom: {report['chi_df']}",
            f"  p-value: {report['chi_p_value']:.4f}",
            f"  Significance level: {alpha:.2f}",
        ]
        if report["chi_note"]:
            lines.append(f"  Note: {report['chi_note']}")
        verdict = "Reasonable" if report["reasonable"] else "Unreasonable"
        lines += [
            "",
            f"Automatic marking: {report['mark']}",
            f"Randomness mark: {report['randomness_mark']}",
            f"Result: {verdict}",
            f"Conclusion: {report['conclusion']}",
            "=====================================",
        ]
        return lines

    # ----- Report content and export --------------------------------------

    def _results_section(self):
        lines = ["========== Draw Results =========="]
        if not self.results:
            lines.append("No draw results available.")
            return lines
        for prize_name, winners in self.results.items():
            lines.append(f"--- {prize_name} ({len(winners)} winner(s)) ---")
            if not winners:
                lines.append("  (no winners drawn)")
                continue
            lines.append(f"  {'No.':>4}  {'Name':<12}  {'Employee ID':<12}  {'Dept':<5}  "
                         f"{'Points':>7}  {'Tenure(m)':>9}")
            for number, winner in enumerate(winners, start=1):
                lines.append(
                    f"  {number:>4}  {winner['name']:<12}  {winner['employee_id']:<12}  "
                    f"{_department_of(winner['employee_id']):<5}  {winner['score']:>7}  "
                    f"{winner['tenure']:>9}"
                )
        return lines

    def generate_report_content(self, employees):
        now = datetime.now()
        lines = [
            "=" * 60,
            self.REPORT_TITLE,
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "=" * 60,
            "",
        ]
        lines += self._results_section()
        lines.append("")
        lines += self._fairness_section(employees)
        return "\n".join(lines) + "\n"

    def _build_result_path(self):
        """Build lottery_result_YYYYMMDD_HHMMSS.txt in the output directory.

        The timestamp is taken from this module's datetime at save time. If the
        name already exists, wait until the next second for a fresh timestamp.
        """
        directory = self.file_utils.output_dir
        while True:
            stamp = datetime.now().strftime(self.TIMESTAMP_FORMAT)
            path = os.path.join(directory, f"{self.RESULT_FILE_PREFIX}_{stamp}.txt")
            if not os.path.exists(path):
                return path
            time.sleep(1.0)

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._build_result_path()
        saved_path = self.file_utils.write_text(path, content)
        self.last_report_path = saved_path
        return saved_path
