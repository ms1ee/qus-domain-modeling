"""Result presentation, fairness testing and TXT report export."""

import math
import statistics
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_sf, two_tailed_t_p_value

RESET_COLOR = "\033[0m"
# First Prize: red, Second Prize: blue, Third Prize: green, others: default.
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]


def _department_of(employee_id):
    return employee_id[:2]


class ResultDisplay:
    """Displays draw results, evaluates fairness and saves reports."""

    SIGNIFICANCE_LEVEL = 0.05
    REPORT_TITLE = "Cheng Qingdao District 1 Lottery Report"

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

    # ----- Fairness evaluation --------------------------------------------

    def evaluate_fairness(self, employees):
        """Run the statistical tests and return the results as a dict."""
        if not employees:
            raise ValueError("No employees available for fairness evaluation.")
        winners = [w for group in self.results.values() for w in group]
        alpha = self.SIGNIFICANCE_LEVEL

        population_scores = [float(e["score"]) for e in employees]
        overall_mean = statistics.fmean(population_scores)
        winner_scores = [float(w["score"]) for w in winners]
        n = len(winner_scores)

        # Test 1: one-sample t-test of winners' mean points against the overall mean.
        t_note = ""
        winner_mean = None
        t_stat = 0.0
        t_df = max(n - 1, 0)
        if n == 0:
            p_t = 1.0
            t_note = "No winners drawn; test not evaluable."
        elif n < 2:
            p_t = 1.0
            winner_mean = winner_scores[0]
            t_note = "Fewer than 2 winners; test not meaningful."
        else:
            winner_mean = statistics.fmean(winner_scores)
            sd = statistics.stdev(winner_scores)
            if sd == 0:
                if winner_mean == overall_mean:
                    t_stat, p_t = 0.0, 1.0
                else:
                    t_stat, p_t = math.inf, 0.0
                    t_note = "Zero variance among winners; mean differs from overall mean."
            else:
                t_stat = (winner_mean - overall_mean) / (sd / math.sqrt(n))
                p_t = two_tailed_t_p_value(t_stat, t_df)

        # Test 2: chi-square goodness-of-fit of department winner counts vs headcount proportions.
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
            else:
                expected = 0.0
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
                            + "; chi-square approximation is approximate.")

        reasonable = total_wins > 0 and p_t >= alpha and p_chi >= alpha
        if total_wins == 0:
            conclusion = "NOT EVALUATED: no winners were drawn."
        elif reasonable:
            conclusion = ("REASONABLE: no statistically significant deviation was found in either "
                          "the participation-point mean or the department distribution.")
        else:
            failed = []
            if p_t < alpha:
                failed.append("participation-point mean")
            if p_chi < alpha:
                failed.append("department distribution")
            conclusion = ("REVIEW RECOMMENDED: statistically significant deviation detected in "
                          + " and ".join(failed) + ". Note that score- or tenure-weighted "
                          "prizes are designed to favour higher values, so such deviations "
                          "may be expected by design.")

        return {
            "winner_count": total_wins,
            "overall_mean": overall_mean,
            "winner_mean": winner_mean,
            "t_statistic": t_stat,
            "t_df": t_df,
            "t_p_value": p_t,
            "t_note": t_note,
            "chi_statistic": chi_stat,
            "chi_df": chi_df,
            "chi_p_value": p_chi,
            "chi_note": chi_note,
            "departments": rows,
            "significance_level": alpha,
            "reasonable": reasonable,
            "conclusion": conclusion,
        }

    def _fairness_section(self, employees):
        report = self.evaluate_fairness(employees)
        alpha = report["significance_level"]
        lines = [
            "========== Fairness Report ==========",
            f"Winner draws evaluated: {report['winner_count']}",
            "",
            "Test 1: One-sample t-test (winners' mean participation points vs overall mean)",
        ]
        if report["winner_mean"] is None:
            lines.append("  Winners' mean points: N/A")
        else:
            lines.append(f"  Overall mean points: {report['overall_mean']:.4f}")
            lines.append(f"  Winners' mean points: {report['winner_mean']:.4f}")
        lines += [
            f"  t statistic: {report['t_statistic']:.4f}",
            f"  Degrees of freedom: {report['t_df']}",
            f"  p-value (two-tailed): {report['t_p_value']:.4f}",
            f"  Significance level: {alpha:.2f}",
        ]
        if report["t_note"]:
            lines.append(f"  Note: {report['t_note']}")
        lines += [
            "",
            "Test 2: Chi-square goodness-of-fit (department winner ratio vs headcount proportion)",
            f"  {'Dept':<6}{'Headcount':>10}{'Proportion':>12}{'Winners':>9}{'Win ratio':>11}",
        ]
        for row in report["departments"]:
            lines.append(
                f"  {row['code']:<6}{row['headcount']:>10}{row['proportion']:>12.2%}"
                f"{row['winners']:>9}{row['winner_ratio']:>11.2%}"
            )
        lines += [
            f"  Chi-square statistic: {report['chi_statistic']:.4f}",
            f"  Degrees of freedom: {report['chi_df']}",
            f"  p-value: {report['chi_p_value']:.4f}",
            f"  Significance level: {alpha:.2f}",
        ]
        if report["chi_note"]:
            lines.append(f"  Note: {report['chi_note']}")
        verdict = "REASONABLE" if report["reasonable"] else "NOT REASONABLE / REVIEW"
        lines += [
            "",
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

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self.file_utils.timestamped_path("lottery_report", "txt")
        saved_path = self.file_utils.write_text(path, content)
        self.last_report_path = saved_path
        return saved_path
