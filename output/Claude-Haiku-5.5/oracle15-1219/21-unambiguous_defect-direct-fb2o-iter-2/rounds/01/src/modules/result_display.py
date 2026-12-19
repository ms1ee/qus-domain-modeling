"""Result presentation, fairness verification and report export."""

import math
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils

PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
RESET_COLOR = "\033[0m"
SIGNIFICANCE_LEVEL = 0.05

_MAX_ITER = 300
_EPS = 3e-12
_FPMIN = 1e-300


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (Lentz's method)."""
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < _FPMIN:
        d = _FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, _MAX_ITER + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
              + a * math.log(x) + b * math.log(1.0 - x))
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _t_two_sided_p(t: float, df: float) -> float:
    """Exact two-sided p-value of Student's t distribution."""
    x = df / (df + t * t)
    return _betainc(df / 2.0, 0.5, x)


def _gammaincc(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(_MAX_ITER):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        return 1.0 - total * math.exp(log_prefix)
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return math.exp(log_prefix) * h


def _chi2_survival(x: float, df: int) -> float:
    """Exact chi-square survival function P(X >= x)."""
    if df < 1 or x <= 0:
        return 1.0
    return _gammaincc(df / 2.0, x / 2.0)


class ResultDisplay:
    """Displays draw results, computes fairness report and saves TXT reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results: dict) -> None:
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: [dict(w) for w in winners]
                         for name, winners in results.items()}

    def has_results(self) -> bool:
        return bool(self._results)

    # ---------------------------------------------------------- console output
    def display_results(self) -> None:
        """Print winners grouped by prize with per-prize colours."""
        if not self._results:
            print("暂无抽奖结果。")
            return

        for index, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            print(f"{color}=== {name}（{len(winners)}人）==={reset}")
            if not winners:
                print(f"{color}  （无中奖者：抽奖已终止或候选人不足）{reset}")
            for position, winner in enumerate(winners, start=1):
                print(f"{color}  {position}. {self._format_winner(winner)}{reset}")
            print()

    def display_fairness_report(self, employees: list) -> None:
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    # ------------------------------------------------------------ report/file
    def generate_report_content(self, employees: list) -> str:
        """Return the full plain-text report content (results + fairness)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "== Draw Results ==",
        ]
        lines.extend(self._result_lines())
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: list) -> str:
        """Save the report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped_text("lottery_report", content)

    # -------------------------------------------------------------- helpers
    @staticmethod
    def _department(employee_id: str) -> str:
        return employee_id[:2]

    def _format_winner(self, winner: dict) -> str:
        return (f"{winner['name']} | ID: {winner['employee_id']} | "
                f"Dept: {self._department(winner['employee_id'])} | "
                f"Points: {winner['score']} | Tenure: {winner['tenure']} months")

    def _result_lines(self) -> list:
        if not self._results:
            return ["No draw results available."]
        lines = []
        for name, winners in self._results.items():
            lines.append(f"[{name}] winners: {len(winners)}")
            if not winners:
                lines.append("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                lines.append(f"  {position}. {self._format_winner(winner)}")
            lines.append("")
        return lines

    def _unique_winners(self) -> list:
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _fairness_lines(self, employees: list) -> list:
        lines = ["== Fairness Report =="]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._unique_winners()
        n = len(winners)
        if n == 0:
            lines.append("No winners to evaluate.")
            return lines

        total = len(employees)
        all_scores = [e["score"] for e in employees]
        population_mean = sum(all_scores) / total
        winner_scores = [w["score"] for w in winners]
        winner_mean = sum(winner_scores) / n

        lines.append(f"Overall mean participation points: {population_mean:.2f} (N={total})")
        lines.append(f"Winners mean participation points: {winner_mean:.2f} (n={n})")

        # Test 1: one-sample t-test of winners' mean points against the overall mean.
        # The winners' standard deviation is estimated from the sample (unknown sigma).
        if n < 2:
            mean_ok = True
            lines.append("Mean-points t-test: skipped (sample size below 2).")
        else:
            sample_var = sum((x - winner_mean) ** 2 for x in winner_scores) / (n - 1)
            sample_std = math.sqrt(sample_var)
            if sample_std == 0:
                mean_ok = winner_mean == population_mean
                lines.append("Mean-points t-test: skipped (winners have identical points).")
            else:
                t_stat = (winner_mean - population_mean) / (sample_std / math.sqrt(n))
                p_mean = _t_two_sided_p(t_stat, n - 1)
                mean_ok = p_mean >= SIGNIFICANCE_LEVEL
                lines.append(f"Mean-points one-sample t-test: t={t_stat:.3f}, "
                             f"df={n - 1}, two-sided p-value={p_mean:.4f}")

        # Test 2: chi-square goodness-of-fit of department winner counts.
        staff_counts = Counter(self._department(e["employee_id"]) for e in employees)
        winner_counts = Counter(self._department(w["employee_id"]) for w in winners)
        chi2 = 0.0
        low_expected = 0
        lines.append("Department comparison (winner ratio vs. department proportion):")
        lines.append(f"  {'Dept':<6}{'Staff%':>10}{'Winner%':>10}{'Expected':>10}{'Observed':>10}")
        for dept in sorted(staff_counts):
            share = staff_counts[dept] / total
            expected = n * share
            observed = winner_counts.get(dept, 0)
            chi2 += (observed - expected) ** 2 / expected
            if expected < 5:
                low_expected += 1
            lines.append(
                f"  {dept:<6}{share * 100:>9.2f}%{observed / n * 100:>9.2f}%"
                f"{expected:>10.2f}{observed:>10d}")

        df = len(staff_counts) - 1
        if df >= 1:
            p_dept = _chi2_survival(chi2, df)
            lines.append(f"Chi-square goodness-of-fit: chi2={chi2:.3f}, df={df}, "
                         f"p-value={p_dept:.4f}")
        else:
            p_dept = 1.0
            lines.append("Chi-square test: skipped (only one department).")
        if low_expected:
            lines.append(f"Note: {low_expected} department(s) have expected count < 5; "
                         f"the chi-square approximation is less reliable.")

        dept_ok = p_dept >= SIGNIFICANCE_LEVEL
        lines.append("Note: points/tenure weighting is expected to raise the winners' mean; "
                     "a significant mean deviation may be by design.")
        if mean_ok and dept_ok:
            lines.append("Verdict: REASONABLE - no statistically significant deviation "
                         "detected (alpha=0.05).")
        else:
            lines.append("Verdict: ATTENTION - statistically significant deviation detected; "
                         "review the weighting rules and sample size.")
        return lines
