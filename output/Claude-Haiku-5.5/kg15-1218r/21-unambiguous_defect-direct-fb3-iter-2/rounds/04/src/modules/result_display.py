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


def _population_std(values):
    if not values:
        return 0.0
    mu = _mean(values)
    return math.sqrt(sum((x - mu) ** 2 for x in values) / len(values))


def _two_sided_z_test(sample, mu, sigma):
    """Z-test of the sample mean against a known population mean mu and
    population standard deviation sigma.

    Returns (z, two-sided p-value), or (None, None) when the sample is empty.
    """
    n = len(sample)
    if n < 1:
        return None, None
    xbar = _mean(sample)
    if sigma == 0.0:
        if xbar == mu:
            return 0.0, 1.0
        return math.inf, 0.0
    z_stat = (xbar - mu) / (sigma / math.sqrt(n))
    p_value = math.erfc(abs(z_stat) / math.sqrt(2.0))
    return z_stat, p_value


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


def _chi_squared_sf(stat, df):
    """Survival function (p-value) of the chi-squared distribution."""
    return _regularized_gamma_q(df / 2.0, stat / 2.0)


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
        population_sd = _population_std(population_scores)
        winner_scores = [w["score"] for w in winners]
        winner_mean = _mean(winner_scores)
        z_stat, z_p = _two_sided_z_test(winner_scores, population_mean, population_sd)

        dept_rows, chi_stat, chi_df, chi_p, small_expected = self._department_chi_square(
            winners, employees
        )

        p_values = [p for p in (z_p, chi_p) if p is not None]
        if not p_values:
            verdict = "INSUFFICIENT DATA"
        elif all(p >= SIGNIFICANCE_LEVEL for p in p_values):
            verdict = "REASONABLE"
        else:
            verdict = "UNREASONABLE"

        return {
            "population_size": len(employees),
            "population_mean": population_mean,
            "population_sd": population_sd,
            "winner_entries": len(winners),
            "winner_mean": winner_mean,
            "z_stat": z_stat,
            "z_p": z_p,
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
        p_value = _chi_squared_sf(chi_stat, df) if df >= 1 else None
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
            f"Overall mean points: {analysis['population_mean']:.2f} | "
            f"Overall std dev: {analysis['population_sd']:.2f}"
        )

        lines.append("")
        lines.append("[Test 1] Mean participation points of winners vs overall mean (Z-test)")
        lines.append(f"  Winners' mean points : {analysis['winner_mean']:.2f}")
        lines.append(f"  Overall mean points  : {analysis['population_mean']:.2f}")
        if analysis["z_p"] is None:
            lines.append("  Insufficient winners for the Z-test.")
        else:
            lines.append(
                f"  Z-statistic = {analysis['z_stat']:.4f}, "
                f"two-sided p-value = {analysis['z_p']:.4f}"
            )
            if analysis["z_p"] >= SIGNIFICANCE_LEVEL:
                lines.append("  Conclusion: no significant difference from the overall mean.")
            else:
                lines.append("  Conclusion: winners' mean points differ significantly from the overall mean.")

        lines.append("")
        lines.append("[Test 2] Department winner ratios vs department proportions (Chi-squared test)")
        lines.append("  Dept | Headcount | Headcount share | Winners | Expected winners")
        for dept, headcount, share, obs, expected in analysis["dept_rows"]:
            lines.append(
                f"  {dept:>4} | {headcount:>9} | {share * 100:>14.2f}% | "
                f"{obs:>7} | {expected:>16.2f}"
            )
        if analysis["chi_p"] is None:
            lines.append("  Insufficient departments for the Chi-squared test (at least 2 required).")
        else:
            lines.append(
                f"  Chi-squared statistic = {analysis['chi_stat']:.4f}, df = {analysis['chi_df']}, "
                f"p-value = {analysis['chi_p']:.4f}"
            )
            if analysis["chi_p"] >= SIGNIFICANCE_LEVEL:
                lines.append("  Conclusion: department winner ratios are consistent with department proportions.")
            else:
                lines.append("  Conclusion: department winner ratios deviate significantly from department proportions.")
        if analysis["small_expected"]:
            lines.append("  Note: some expected counts are below 5; the Chi-squared approximation is less reliable.")

        lines.append("")
        verdict = analysis["verdict"]
        if verdict == "REASONABLE":
            lines.append("Result mark: REASONABLE - the results look reasonable (no significant deviation at alpha = 0.05).")
        elif verdict == "UNREASONABLE":
            lines.append("Result mark: UNREASONABLE - a statistically significant deviation was detected; please review.")
        else:
            lines.append("Result mark: INSUFFICIENT DATA - not enough winners to evaluate fairness.")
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
