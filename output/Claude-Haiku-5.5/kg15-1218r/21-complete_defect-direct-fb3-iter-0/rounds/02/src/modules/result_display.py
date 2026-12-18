"""Result presentation, fairness analysis, and report generation."""

import datetime
import math
import statistics
from collections import Counter
from typing import Dict, List

from utils.file_utils import FileUtils


PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]  # red, blue, green
COLOR_RESET = "\033[0m"


def _regularized_gamma_q(a: float, x: float) -> float:
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    eps = 1e-12
    tiny = 1e-300
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * eps:
                break
        p_value = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p_value))
    # Continued fraction (modified Lentz) for Q(a, x)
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
        if abs(delta - 1.0) < eps:
            break
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_squared_survival(chi2: float, df: int) -> float:
    """P(X >= chi2) for a chi-squared distribution with df degrees of freedom."""
    if df <= 0 or chi2 <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, chi2 / 2.0)


class ResultDisplay:
    """Displays draw results and generates fairness reports."""

    ALPHA = 0.05

    def __init__(self) -> None:
        self._results: Dict[str, List[dict]] = {}
        self._file_utils = FileUtils()

    def set_results(self, results: Dict[str, List[dict]]) -> None:
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self) -> bool:
        return bool(self._results)

    def _all_winners(self) -> List[dict]:
        winners: List[dict] = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    @staticmethod
    def _department(employee_id: str) -> str:
        return employee_id[:2]

    def _winner_rows(self, winners: List[dict], color: str = "") -> List[str]:
        header = (
            f"{'No.':<5}{'Name':<16}{'Employee ID':<14}"
            f"{'Dept':<7}{'Points':>8}{'Tenure(m)':>11}"
        )
        lines = [header, "-" * len(header)]
        for index, emp in enumerate(winners, start=1):
            row = (
                f"{index:<5}{emp['name']:<16}{emp['employee_id']:<14}"
                f"{self._department(emp['employee_id']):<7}"
                f"{emp['score']:>8}{emp['tenure']:>11}"
            )
            lines.append(f"{color}{row}{COLOR_RESET if color else ''}")
        return lines

    def display_results(self) -> None:
        """Print winners grouped by prize with colors per prize tier."""
        if not self._results:
            print("No draw results available.")
            return
        for index, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else ""
            title = f"=== {name} ==="
            print(f"{color}{title}{COLOR_RESET if color else ''}")
            if not winners:
                print("  No winners (draw terminated or no candidates).")
            else:
                for line in self._winner_rows(winners, color):
                    print(line)
            print()

    def _results_section(self) -> List[str]:
        lines = ["DRAW RESULTS", "=" * 60]
        if not self._results:
            lines.append("No draw results available.")
        for name, winners in self._results.items():
            lines.append(f"\n[{name}]")
            if not winners:
                lines.append("No winners.")
            else:
                lines.extend(self._winner_rows(winners))
        lines.append("")
        return lines

    def _fairness_lines(self, employees: List[dict]) -> List[str]:
        lines = ["FAIRNESS REPORT", "=" * 60]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._all_winners()
        if not winners:
            lines.append("No winners recorded; fairness analysis cannot be performed.")
            return lines

        # 1. Z-test on participation points
        population_scores = [float(e["score"]) for e in employees]
        pop_mean = statistics.fmean(population_scores)
        pop_sd = statistics.pstdev(population_scores)
        winner_scores = [float(w["score"]) for w in winners]
        winner_mean = statistics.fmean(winner_scores)
        n = len(winner_scores)

        lines.append("1. Participation points: winners vs overall (Z-test)")
        lines.append(f"   Overall mean points : {pop_mean:.4f}")
        lines.append(f"   Winners mean points : {winner_mean:.4f}")
        lines.append(f"   Population std dev  : {pop_sd:.4f}")
        lines.append(f"   Number of winners   : {n}")
        if pop_sd == 0:
            z_value = 0.0
            z_p_value = 1.0
            lines.append("   Note: all employees have identical points; Z-test is degenerate.")
        else:
            z_value = (winner_mean - pop_mean) / (pop_sd / math.sqrt(n))
            z_p_value = math.erfc(abs(z_value) / math.sqrt(2.0))
        lines.append(f"   Z statistic         : {z_value:.4f}")
        lines.append(f"   p-value (two-sided) : {z_p_value:.4f}")
        if z_p_value < self.ALPHA:
            lines.append(
                f"   Conclusion: difference is statistically significant (alpha = {self.ALPHA})."
            )
        else:
            lines.append(
                f"   Conclusion: no statistically significant difference (alpha = {self.ALPHA})."
            )
        lines.append("")

        # 2. Department-wise comparison with chi-squared goodness-of-fit test
        headcount = Counter(self._department(e["employee_id"]) for e in employees)
        win_counts = Counter(self._department(w["employee_id"]) for w in winners)
        total_people = len(employees)
        total_winners = len(winners)
        departments = sorted(set(headcount) | set(win_counts))

        lines.append("2. Department-wise winner ratios vs department proportions")
        lines.append(
            f"   {'Dept':<8}{'Headcount':>10}{'Headcount%':>12}"
            f"{'Winners':>9}{'Winner%':>10}{'WinRate%':>10}{'Expected':>10}"
        )
        chi2 = 0.0
        for dept in departments:
            hc = headcount.get(dept, 0)
            wc = win_counts.get(dept, 0)
            hc_pct = hc / total_people * 100 if total_people else 0.0
            win_pct = wc / total_winners * 100 if total_winners else 0.0
            rate = wc / hc * 100 if hc else 0.0
            expected = total_winners * hc / total_people if total_people else 0.0
            if expected > 0:
                chi2 += (wc - expected) ** 2 / expected
            lines.append(
                f"   {dept:<8}{hc:>10}{hc_pct:>11.2f}%{wc:>9}{win_pct:>9.2f}%"
                f"{rate:>9.2f}%{expected:>10.2f}"
            )
        df = len(departments) - 1
        chi_p_value = chi_squared_survival(chi2, df)
        lines.append("")
        lines.append("   Chi-squared goodness-of-fit test (winners vs department proportions)")
        lines.append(f"   Chi-squared statistic : {chi2:.4f}")
        lines.append(f"   Degrees of freedom    : {max(df, 0)}")
        lines.append(f"   p-value               : {chi_p_value:.4f}")
        if df <= 0:
            lines.append("   Note: only one department; chi-squared test is degenerate.")
        if chi_p_value < self.ALPHA:
            lines.append(
                f"   Conclusion: winner distribution deviates from department proportions "
                f"(alpha = {self.ALPHA})."
            )
        else:
            lines.append(
                f"   Conclusion: winner distribution is consistent with department proportions "
                f"(alpha = {self.ALPHA})."
            )
        lines.append("")

        # 3. Automatic randomness marking
        z_passed = z_p_value >= self.ALPHA
        chi_passed = chi_p_value >= self.ALPHA
        score = int(z_passed) + int(chi_passed)
        randomness_pass = score == 2
        lines.append("3. Randomness automatic marking")
        lines.append(f"   Z-test check (p >= {self.ALPHA})          : {'PASS' if z_passed else 'FAIL'}")
        lines.append(f"   Chi-squared check (p >= {self.ALPHA})     : {'PASS' if chi_passed else 'FAIL'}")
        lines.append(f"   Automatic marking score: {score}/2")
        lines.append(f"   Randomness verdict: {'PASS' if randomness_pass else 'FAIL'}")
        lines.append("")
        return lines

    def display_fairness_report(self, employees: List[dict]) -> None:
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees: List[dict]) -> str:
        """Build the full TXT report content (results and fairness report)."""
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {timestamp}",
            "",
        ]
        lines.extend(self._results_section())
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: List[dict]) -> str:
        """Save the report as a TXT file (lottery_results_YYYYMMDD_HHMMSS.txt)."""
        content = self.generate_report_content(employees)
        path = self._file_utils.make_output_path("lottery_results")
        return self._file_utils.write_text(path, content)
