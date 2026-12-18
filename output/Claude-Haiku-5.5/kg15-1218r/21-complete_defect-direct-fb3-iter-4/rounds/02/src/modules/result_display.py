"""Result presentation, fairness analysis and report generation."""

import math
import statistics
from collections import Counter
from datetime import datetime

from modules.employee_manager import department_of
from utils.file_utils import FileUtils

RESET = "\033[0m"
# Index in the prize order -> colour: First red, Second blue, Third green.
PRIZE_COLORS = {0: "\033[91m", 1: "\033[94m", 2: "\033[92m"}


def _gammaincc(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x), then Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction (modified Lentz) for Q(a, x).
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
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
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_square_sf(statistic, df):
    """Survival function (p-value) of the chi-squared distribution."""
    if df <= 0:
        return 1.0
    return _gammaincc(df / 2.0, statistic / 2.0)


class ResultDisplay:
    """Displays draw results and generates fairness reports."""

    ALPHA = 0.05

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.results = {}

    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self.results)

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    # ------------------------------------------------------- terminal views
    def display_results(self, use_color=True):
        """Print winners grouped by prize with colours per prize rank."""
        if not self.results:
            print("暂无抽奖结果。")
            return
        print("\n===== 抽奖结果 =====")
        for index, (name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS.get(index, "") if use_color else ""
            reset = RESET if color else ""
            print(f"{color}--- {name}（{len(winners)} 人）---{reset}")
            if not winners:
                print(f"{color}  （无中奖者）{reset}")
            for i, w in enumerate(winners, start=1):
                print(
                    f"{color}  {i}. 姓名：{w['name']}  工号：{w['employee_id']}  "
                    f"部门：{department_of(w['employee_id'])}  积分：{w['score']}  "
                    f"工龄：{w['tenure']}个月{reset}"
                )

    def display_fairness_report(self, employees):
        print("\n".join(self._fairness_lines(employees)))

    # --------------------------------------------------------- report text
    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        lines += self._results_lines()
        lines.append("")
        lines += self._fairness_lines(employees)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self.file_utils.make_output_path("lottery_result")
        return self.file_utils.write_text(path, content)

    def _results_lines(self):
        lines = ["=== Draw Results ==="]
        if not self.results:
            lines.append("No draw results.")
            return lines
        for name, winners in self.results.items():
            lines.append(f"Prize: {name} ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners - draw terminated or no candidates)")
            for i, w in enumerate(winners, start=1):
                lines.append(
                    f"  {i}. Name: {w['name']} | ID: {w['employee_id']} | "
                    f"Dept: {department_of(w['employee_id'])} | "
                    f"Points: {w['score']} | Tenure: {w['tenure']} months"
                )
        return lines

    # ------------------------------------------------------------ fairness
    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners were drawn; fairness tests cannot be performed.")
            return lines

        # ---- Test 1: Z-test on participation points -----------------------
        all_scores = [float(e["score"]) for e in employees]
        pop_mean = statistics.fmean(all_scores)
        pop_sd = statistics.pstdev(all_scores)

        win_scores = [float(w["score"]) for w in winners]
        n = len(win_scores)
        win_mean = statistics.fmean(win_scores)

        if pop_sd == 0:
            z = 0.0
            z_p = 1.0
            sd_note = " (population standard deviation is 0; no variation to test)"
        else:
            z = (win_mean - pop_mean) / (pop_sd / math.sqrt(n))
            z_p = math.erfc(abs(z) / math.sqrt(2))
            sd_note = ""

        z_pass = z_p >= self.ALPHA
        if z_pass:
            z_conclusion = (f"No significant difference at alpha={self.ALPHA} "
                            "(winners' points consistent with overall mean).")
        else:
            z_conclusion = (f"Significant difference at alpha={self.ALPHA} "
                            "(winners' points differ from overall mean).")

        lines += [
            "",
            "1. Participation points: one-sample Z-test (winners vs. overall)",
            f"   Overall mean points : {pop_mean:.4f} (std dev {pop_sd:.4f}, N={len(all_scores)})",
            f"   Winners mean points : {win_mean:.4f} (N={n})",
            f"   Z statistic         : {z:.4f}{sd_note}",
            f"   Two-sided p-value   : {z_p:.4f}",
            f"   Conclusion          : {z_conclusion}",
        ]

        # ---- Test 2: Chi-squared goodness-of-fit on departments -----------
        total_counts = Counter(department_of(e["employee_id"]) for e in employees)
        win_counts = Counter(department_of(w["employee_id"]) for w in winners)
        total_emp = len(employees)
        total_win = len(winners)

        chi2 = 0.0
        for dept in total_counts:
            expected = total_win * total_counts[dept] / total_emp
            observed = win_counts.get(dept, 0)
            chi2 += (observed - expected) ** 2 / expected
        df = len(total_counts) - 1
        chi_p = chi_square_sf(chi2, df)
        chi_pass = chi_p >= self.ALPHA
        chi_note = " (only one department; no variation to test)" if df == 0 else ""
        if chi_pass:
            chi_conclusion = (f"No significant difference at alpha={self.ALPHA} "
                              "(winner distribution matches department proportions).")
        else:
            chi_conclusion = (f"Significant difference at alpha={self.ALPHA} "
                              "(winner distribution deviates from department proportions).")

        lines += [
            "",
            "2. Department winner ratio vs. department proportion: chi-squared goodness-of-fit test",
            f"   {'Dept':<8}{'Employees':<12}{'Emp share %':<14}{'Expected':<12}"
            f"{'Winners':<10}{'Win share %':<14}{'Diff (pp)':<12}",
        ]
        for dept in sorted(total_counts):
            emp_share = total_counts[dept] / total_emp * 100
            expected = total_win * total_counts[dept] / total_emp
            wc = win_counts.get(dept, 0)
            win_share = wc / total_win * 100
            diff = win_share - emp_share
            lines.append(
                f"   {dept:<8}{total_counts[dept]:<12}{emp_share:<14.2f}"
                f"{expected:<12.4f}{wc:<10}{win_share:<14.2f}{diff:+.2f}"
            )
        lines += [
            "   (shares in %; difference = winner share - employee share, in percentage points)",
            f"   Chi-squared statistic : {chi2:.4f}",
            f"   Degrees of freedom    : {df}{chi_note}",
            f"   p-value               : {chi_p:.4f}",
            f"   Conclusion            : {chi_conclusion}",
        ]

        # ---- Randomness Automatic Marking ----------------------------------
        score = int(z_pass) + int(chi_pass)
        mark = "PASS" if score == 2 else "FAIL"
        lines += [
            "",
            "3. Randomness Automatic Marking",
            f"   Test 1 - Z-test on points         : {'PASS' if z_pass else 'FAIL'} (p = {z_p:.4f})",
            f"   Test 2 - Chi-squared on departments: {'PASS' if chi_pass else 'FAIL'} (p = {chi_p:.4f})",
            f"   Randomness score                  : {score}/2",
            f"   RANDOMNESS MARK: {mark}",
            f"   (each test must have p >= {self.ALPHA} to pass)",
        ]
        return lines
