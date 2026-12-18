"""Result presentation, fairness verification and report generation."""

import math
import os
from datetime import datetime

from utils.file_utils import FileUtils


ANSI_RESET = "\033[0m"
# Colors by rank in draw order: First Prize red, Second Prize blue, Third Prize green.
RANK_COLORS = ["\033[31m", "\033[34m", "\033[32m"]
SIGNIFICANCE_LEVEL = 0.05
REPORT_DIRECTORY = "output"


# ---------------------------------------------------------------------- #
# Statistical helpers (standard library only)
# ---------------------------------------------------------------------- #
def _mean(values):
    return sum(values) / len(values) if values else 0.0


def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (modified Lentz)."""
    max_iter = 300
    eps = 3e-14
    fpmin = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _regularized_beta(a, b, x):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _t_two_sided_p(t, df):
    """Two-sided p-value of Student's t distribution."""
    if df <= 0:
        return None
    if math.isinf(t):
        return 0.0
    x = df / (df + t * t)
    return _regularized_beta(df / 2.0, 0.5, x)


def _regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-15:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p)
    b = x + 1.0 - a
    c = 1.0 / 1e-300
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < 1e-300:
            d = 1e-300
        c = b + an / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(log_prefix) * h


def _chi_square_sf(stat, df):
    """Survival function (p-value) of the chi-square distribution."""
    return _regularized_gamma_q(df / 2.0, stat / 2.0)


def _one_sample_t(sample, mu):
    """One-sample t-test. Returns (t, df, two-sided p) or (None, None, None)."""
    n = len(sample)
    if n < 2:
        return None, None, None
    xbar = _mean(sample)
    variance = sum((x - xbar) ** 2 for x in sample) / (n - 1)
    if variance == 0.0:
        if xbar == mu:
            return 0.0, n - 1, 1.0
        return math.inf, n - 1, 0.0
    t_stat = (xbar - mu) / math.sqrt(variance / n)
    return t_stat, n - 1, _t_two_sided_p(t_stat, n - 1)


def _department(employee):
    return str(employee["employee_id"])[:2]


class ResultDisplay:
    """Displays draw results and fairness reports, and saves TXT reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def set_results(self, results):
        """Store results: dict of prize name -> list of employees (draw order)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self):
        if not self._results:
            print("No draw results available.")
            return
        for line in self._result_lines(colored=True):
            print(line)

    def _result_lines(self, colored):
        lines = ["", "=== Draw Results ==="]
        for rank, (prize_name, winners) in enumerate(self._results.items()):
            color = RANK_COLORS[rank] if colored and rank < len(RANK_COLORS) else ""
            reset = ANSI_RESET if color else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append("  No winners drawn for this prize.")
            for index, emp in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {index}. Name: {emp['name']} | ID: {emp['employee_id']} "
                    f"| Dept: {_department(emp)} | Points: {emp['score']} "
                    f"| Tenure: {emp['tenure']} month(s){reset}"
                )
            lines.append("")
        return lines

    # ------------------------------------------------------------------ #
    # Fairness
    # ------------------------------------------------------------------ #
    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    def _analyze_fairness(self, employees):
        winners = [w for group in self._results.values() for w in group]
        if not employees or not winners:
            return None

        population_scores = [e["score"] for e in employees]
        population_mean = _mean(population_scores)
        winner_scores = [w["score"] for w in winners]
        winner_mean = _mean(winner_scores)
        t_stat, mean_df, mean_p = _one_sample_t(winner_scores, population_mean)

        dept_rows, chi_stat, chi_df, chi_p, small_expected = self._department_chi_square(
            winners, employees
        )

        p_values = [p for p in (mean_p, chi_p) if p is not None]
        if not p_values:
            verdict = "INSUFFICIENT DATA"
        elif all(p >= SIGNIFICANCE_LEVEL for p in p_values):
            verdict = "PASS"
        else:
            verdict = "ATTENTION"

        return {
            "population_size": len(employees),
            "population_mean": population_mean,
            "winner_entries": len(winners),
            "winner_mean": winner_mean,
            "mean_t": t_stat,
            "mean_df": mean_df,
            "mean_p": mean_p,
            "dept_rows": dept_rows,
            "chi_stat": chi_stat,
            "chi_df": chi_df,
            "chi_p": chi_p,
            "small_expected": small_expected,
            "verdict": verdict,
        }

    @staticmethod
    def _department_chi_square(winners, employees):
        headcount = {}
        for emp in employees:
            dept = _department(emp)
            headcount[dept] = headcount.get(dept, 0) + 1
        observed = {}
        for winner in winners:
            dept = _department(winner)
            observed[dept] = observed.get(dept, 0) + 1

        total_people = len(employees)
        total_winners = len(winners)
        rows = []
        chi_stat = 0.0
        small_expected = False
        for dept in sorted(headcount):
            share = headcount[dept] / total_people
            expected = total_winners * share
            obs = observed.get(dept, 0)
            if expected < 5:
                small_expected = True
            if expected > 0:
                chi_stat += (obs - expected) ** 2 / expected
            rows.append((dept, headcount[dept], share, obs, expected))

        df = len(headcount) - 1
        p_value = _chi_square_sf(chi_stat, df) if df >= 1 else None
        return rows, chi_stat, df, p_value, small_expected

    def _fairness_lines(self, employees):
        lines = ["", "=== Fairness Report ==="]
        analysis = self._analyze_fairness(employees)
        if analysis is None:
            lines.append("No winners available for fairness evaluation.")
            lines.append("")
            return lines

        lines.append(
            f"Employees in pool: {analysis['population_size']} | "
            f"Winner entries: {analysis['winner_entries']} | "
            f"Overall mean points: {analysis['population_mean']:.2f}"
        )

        lines.append("")
        lines.append("[Test 1] Mean participation points of winners vs overall mean (one-sample t-test)")
        lines.append(f"  Winners' mean points : {analysis['winner_mean']:.2f}")
        lines.append(f"  Overall mean points  : {analysis['population_mean']:.2f}")
        if analysis["mean_p"] is None:
            lines.append("  Insufficient winners for the t-test (at least 2 required).")
        else:
            lines.append(
                f"  t = {analysis['mean_t']:.4f}, df = {analysis['mean_df']}, "
                f"two-sided p-value = {analysis['mean_p']:.4f}"
            )
            if analysis["mean_p"] >= SIGNIFICANCE_LEVEL:
                lines.append("  Conclusion: no significant difference from the overall mean.")
            else:
                lines.append("  Conclusion: winners' mean points differ significantly from the overall mean.")

        lines.append("")
        lines.append("[Test 2] Department winner ratios vs department proportions (chi-square goodness of fit)")
        lines.append("  Dept | Headcount | Headcount share | Winners | Expected winners")
        for dept, headcount, share, obs, expected in analysis["dept_rows"]:
            lines.append(
                f"  {dept:>4} | {headcount:>9} | {share * 100:>14.2f}% | "
                f"{obs:>7} | {expected:>16.2f}"
            )
        if analysis["chi_p"] is None:
            lines.append("  Insufficient departments for the chi-square test (at least 2 required).")
        else:
            lines.append(
                f"  chi-square = {analysis['chi_stat']:.4f}, df = {analysis['chi_df']}, "
                f"p-value = {analysis['chi_p']:.4f}"
            )
            if analysis["chi_p"] >= SIGNIFICANCE_LEVEL:
                lines.append("  Conclusion: department winner ratios are consistent with department proportions.")
            else:
                lines.append("  Conclusion: department winner ratios deviate significantly from department proportions.")
        if analysis["small_expected"]:
            lines.append("  Note: some expected counts are below 5; the chi-square approximation is less reliable.")

        lines.append("")
        verdict = analysis["verdict"]
        if verdict == "PASS":
            lines.append("Overall verdict: PASS - the results look reasonable (no significant deviation at alpha = 0.05).")
        elif verdict == "ATTENTION":
            lines.append("Overall verdict: ATTENTION - a statistically significant deviation was detected; please review.")
        else:
            lines.append("Overall verdict: INSUFFICIENT DATA - not enough winners to evaluate fairness.")
        lines.append(
            "Note: prizes weighted by participation points or tenure are designed to favour higher values, "
            "so deviations under those rules are expected and should be read together with the weight rule used."
        )
        lines.append("")
        return lines

    # ------------------------------------------------------------------ #
    # Report generation and saving
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        filename = self._file_utils.generate_timestamped_filename("lottery_report", "txt")
        path = os.path.join(REPORT_DIRECTORY, filename)
        return self._file_utils.write_text_file(path, content)
