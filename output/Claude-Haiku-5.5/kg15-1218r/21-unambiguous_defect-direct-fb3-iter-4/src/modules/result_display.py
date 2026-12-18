"""Result presentation, fairness verification and report generation."""

import datetime
import math
import os
import statistics
import sys

from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
SIGNIFICANCE_LEVEL = 0.05
RESULT_FILE_PREFIX = "lottery_result"
_EPS = 3e-16
_FPMIN = 1e-300


def _stdout_is_tty():
    try:
        return bool(sys.stdout.isatty())
    except Exception:
        return False


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    def __init__(self, file_utils=None):
        self.results = {}
        self.file_utils = file_utils or FileUtils()
        self._use_color = _stdout_is_tty()

    def set_results(self, results):
        self.results = dict(results) if results else {}

    # ---------------------------------------------------------- result view
    def display_results(self):
        """Print winners grouped by prize, colour-coded by prize rank."""
        if not self.results:
            print("No draw results available.")
            return
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else ""
            header = f"=== {prize_name} ({len(winners)} winner(s)) ==="
            print(self._colorize(header, color))
            if not winners:
                print("  (no winners)")
            for i, emp in enumerate(winners, start=1):
                line = (
                    f"  {i}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {self._dept(emp)} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months"
                )
                print(self._colorize(line, color))
            print("")

    def _colorize(self, text, color):
        if self._use_color and color:
            return f"{color}{text}{RESET_COLOR}"
        return text

    @staticmethod
    def _dept(emp):
        return str(emp["employee_id"])[:2]

    # ----------------------------------------------------------- fairness
    def _all_winner_entries(self):
        entries = []
        for winners in self.results.values():
            entries.extend(winners)
        return entries

    def compute_fairness(self, employees):
        """Compute fairness statistics: Z-test (mean points) and Chi-squared test (departments)."""
        winners = self._all_winner_entries()
        report = {
            "winner_count": len(winners),
            "z_test": None,
            "chi2_test": None,
            "verdict": "INSUFFICIENT DATA",
            "marking": "FAIL",
            "notes": [],
        }
        if not employees or not winners:
            report["notes"].append("No winners or employee data available for testing.")
            return report

        # --- Test 1: Z-test, winners' mean points vs overall mean
        overall_scores = [e["score"] for e in employees]
        overall_mean = statistics.mean(overall_scores)
        sigma = statistics.stdev(overall_scores) if len(overall_scores) >= 2 else 0.0
        winner_scores = [w["score"] for w in winners]
        n = len(winner_scores)
        winner_mean = statistics.mean(winner_scores)
        if sigma == 0:
            if math.isclose(winner_mean, overall_mean):
                z_stat, p_value = 0.0, 1.0
            else:
                z_stat, p_value = float("inf"), 0.0
        else:
            z_stat = (winner_mean - overall_mean) / (sigma / math.sqrt(n))
            p_value = _z_two_sided_p(z_stat)
        report["z_test"] = {
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "sigma": sigma,
            "z": z_stat,
            "p": p_value,
            "n": n,
        }

        # --- Test 2: Chi-squared test, department winner ratios vs department proportions
        total = len(employees)
        dept_total = {}
        for emp in employees:
            dept_total[self._dept(emp)] = dept_total.get(self._dept(emp), 0) + 1
        dept_won = {}
        for emp in winners:
            dept_won[self._dept(emp)] = dept_won.get(self._dept(emp), 0) + 1

        winner_total = len(winners)
        if len(dept_total) >= 2:
            chi_sq = 0.0
            small_expected = False
            rows = []
            for dept, count in sorted(dept_total.items()):
                expected = winner_total * count / total
                observed = dept_won.get(dept, 0)
                if expected < 5:
                    small_expected = True
                chi_sq += (observed - expected) ** 2 / expected
                rows.append((dept, observed, expected, count / total))
            df = len(dept_total) - 1
            p_value = _chi2_sf(chi_sq, df)
            report["chi2_test"] = {
                "chi_sq": chi_sq,
                "df": df,
                "p": p_value,
                "rows": rows,
                "small_expected": small_expected,
            }
            if small_expected:
                report["notes"].append(
                    "Some expected department counts are below 5; "
                    "the Chi-squared approximation is less reliable."
                )
        else:
            report["notes"].append("Chi-squared test skipped: fewer than 2 departments.")

        # --- Verdict and randomness marking
        tests = [t for t in (report["z_test"], report["chi2_test"]) if t]
        if tests:
            reasonable = all(t["p"] >= SIGNIFICANCE_LEVEL for t in tests)
            report["verdict"] = "REASONABLE" if reasonable else "NOT REASONABLE (REVIEW RECOMMENDED)"
            report["marking"] = "PASS" if reasonable else "FAIL"
        report["notes"].append(
            "Note: points- or tenure-weighted draws intentionally favour some employees; "
            "deviations are expected for such prizes."
        )
        return report

    def _fairness_lines(self, employees):
        report = self.compute_fairness(employees)
        lines = ["=== Fairness Report ===", ""]
        lines.append(f"Total winners (entries): {report['winner_count']}")
        lines.append("")

        zt = report["z_test"]
        lines.append("1) Mean participation points: winners vs overall (Z-test, z-test)")
        if zt:
            lines.append(f"   Overall mean points: {zt['overall_mean']:.2f}")
            lines.append(f"   Overall standard deviation: {zt['sigma']:.4f}")
            lines.append(f"   Winners mean points: {zt['winner_mean']:.2f}")
            lines.append(
                f"   Z-test: z = {zt['z']:.4f}, two-sided p-value = {zt['p']:.4f} (n = {zt['n']})"
            )
        else:
            lines.append("   Z-test: not available.")
        lines.append("")

        ct = report["chi2_test"]
        lines.append(
            "2) Department winner ratios vs department proportions "
            "(Chi-squared test, chi-square test, chi2)"
        )
        if ct:
            lines.append("   Dept | Winners | Expected | Dept share")
            for dept, observed, expected, share in ct["rows"]:
                lines.append(
                    f"   {dept:>4} | {observed:>7} | {expected:>8.2f} | {share:>9.1%}"
                )
            lines.append(
                f"   Chi-squared test: chi2 = {ct['chi_sq']:.4f}, df = {ct['df']}, "
                f"p-value = {ct['p']:.4f}"
            )
        else:
            lines.append("   Chi-squared test: not available.")
        lines.append("")

        for note in report["notes"]:
            lines.append(f"Note: {note}")
        if report["notes"]:
            lines.append("")

        lines.append(f"Result (alpha = {SIGNIFICANCE_LEVEL}): {report['verdict']}")
        if report["marking"] == "PASS":
            lines.append("Randomness marking: PASS - the results are reasonable and look random.")
        elif report["verdict"] == "INSUFFICIENT DATA":
            lines.append("Randomness marking: FAIL - insufficient data to evaluate the results.")
        else:
            lines.append(
                "Randomness marking: FAIL - the results are not reasonable; "
                "manual review recommended."
            )
        return lines

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    # ------------------------------------------------------------- report
    def _results_lines(self):
        lines = ["=== Draw Results ===", ""]
        if not self.results:
            lines.append("No draw results available.")
            return lines
        for prize_name, winners in self.results.items():
            lines.append(f"[{prize_name}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners)")
            for i, emp in enumerate(winners, start=1):
                lines.append(
                    f"  {i}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {self._dept(emp)} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months"
                )
            lines.append("")
        return lines

    def generate_report_content(self, employees):
        """Full text content of the TXT report."""
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {now}",
            "",
        ]
        lines.extend(self._results_lines())
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a timestamped TXT file in the current directory; returns its path."""
        content = self.generate_report_content(employees)
        filename = self.file_utils.timestamped_filename(RESULT_FILE_PREFIX, "txt")
        path = os.path.abspath(filename)
        return self.file_utils.write_text(path, content)


# ---------------------------------------------------------------------------
# Statistical helpers (pure standard library)
# ---------------------------------------------------------------------------
def _z_two_sided_p(z):
    """Two-sided p-value for the standard normal distribution."""
    if math.isinf(z):
        return 0.0
    return math.erfc(abs(z) / math.sqrt(2.0))


def _chi2_sf(x, df):
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0 or x <= 0:
        return 1.0
    a = df / 2.0
    z = x / 2.0
    log_prefix = -z + a * math.log(z) - math.lgamma(a)
    if z < a + 1.0:
        # Series for the lower regularized gamma P(a, z)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= z / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        lower = total * math.exp(log_prefix)
        return max(0.0, 1.0 - lower)
    # Continued fraction for the upper regularized gamma Q(a, z)
    b = z + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, 1001):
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
    return min(1.0, math.exp(log_prefix) * h)
