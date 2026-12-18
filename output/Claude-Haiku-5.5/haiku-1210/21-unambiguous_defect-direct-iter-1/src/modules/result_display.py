"""Result presentation, fairness analysis and report generation."""

import datetime
import math
from collections import Counter

from utils.file_utils import FileUtils


RESET = "\033[0m"
RED = "\033[31m"
BLUE = "\033[34m"
GREEN = "\033[32m"

# Colors are assigned by prize position: 1st -> red, 2nd -> blue, 3rd -> green, others default.
PRIZE_COLORS = [RED, BLUE, GREEN]

ALPHA = 0.05


def _department(employee):
    dept = employee.get("department")
    if dept:
        return str(dept)
    return str(employee["employee_id"])[:2]


def _two_sided_z_pvalue(z):
    """Two-sided p-value for a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def _gammaincc(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x < 0 or a <= 0:
        raise ValueError("Invalid arguments for incomplete gamma.")
    if x == 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_continued_fraction(a, x)


def _gamma_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-15:
            break
    log_val = -x + a * math.log(x) - math.lgamma(a)
    return total * math.exp(log_val)


def _gamma_continued_fraction(a, x):
    tiny = 1e-300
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
        if abs(delta - 1.0) < 1e-15:
            break
    log_val = -x + a * math.log(x) - math.lgamma(a)
    return math.exp(log_val) * h


def chi2_survival(statistic, df):
    """P(X >= statistic) for chi-square distribution with df degrees of freedom."""
    if df <= 0:
        return 1.0
    return _gammaincc(df / 2.0, statistic / 2.0)


class ResultDisplay:
    """Displays draw results, computes fairness metrics and saves reports."""

    def __init__(self, file_utils=None):
        self._results = {}
        self._file_utils = file_utils or FileUtils()

    def set_results(self, results):
        """Store draw results (dict of prize name -> list of employees, in draw order)."""
        self._results = dict(results) if results else {}

    # ---------------------------------------------------------------- display
    def display_results(self, use_color=True):
        """Print winners grouped by prize with colors per prize."""
        if not self._results:
            print("No draw results to display.")
            return
        print("=" * 80)
        print("LOTTERY RESULTS")
        print("=" * 80)
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if (use_color and position < len(PRIZE_COLORS)) else ""
            reset = RESET if color else ""
            print(f"{color}[{prize_name}] - {len(winners)} winner(s){reset}")
            if not winners:
                print(f"{color}  (no winners: draw terminated or no candidates){reset}")
            for index, winner in enumerate(winners, start=1):
                print(
                    f"{color}  {index:>3}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {_department(winner)} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months{reset}"
                )
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print(self.generate_report_content(employees))

    def generate_report_content(self, employees):
        """Return the full text of the TXT report (results + fairness analysis)."""
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = []
        lines.append("=" * 72)
        lines.append("Cheng Qingdao District 1 Lottery - Draw Report")
        lines.append(f"Generated at: {now}")
        lines.append("=" * 72)
        lines.append("")
        lines.append("DRAW RESULTS")
        lines.append("-" * 72)
        lines.extend(self._results_lines())
        lines.append("")
        lines.append("FAIRNESS REPORT")
        lines.append("-" * 72)
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path("lottery_report", "txt")
        return self._file_utils.write_text(path, content)

    # ------------------------------------------------------------- formatting
    def _results_lines(self):
        if not self._results:
            return ["No draw results available."]
        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items(), start=1):
            lines.append(f"[{prize_name}] - {len(winners)} winner(s)")
            if not winners:
                lines.append("  (no winners: draw terminated or no candidates)")
            for index, winner in enumerate(winners, start=1):
                lines.append(
                    f"  {index:>3}. Name: {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {_department(winner)} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months"
                )
            lines.append("")
        return lines

    def _unique_winners(self):
        unique = {}
        for winners in self._results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    def _fairness_lines(self, employees):
        data = self._compute_fairness(employees)
        lines = []
        lines.append(f"Population size: {data['population_size']}")
        lines.append(f"Unique winners: {data['winner_count']}")
        lines.append("")
        lines.append("1) Participation points: winners vs. overall mean")
        lines.append(f"   Overall mean points: {data['population_mean']:.4f}")
        if data["winner_mean"] is None:
            lines.append("   Test not computed (insufficient winners or no variance).")
        else:
            lines.append(f"   Winners' mean points: {data['winner_mean']:.4f}")
            lines.append(
                f"   Test: one-sample z-test with finite population correction"
            )
            lines.append(f"   z = {data['mean_z']:.4f}, two-sided p-value = {data['mean_p']:.4f}")
        lines.append("")
        lines.append("2) Department winner ratios vs. department proportions")
        lines.append(
            f"   {'Dept':<8}{'Headcount':>10}{'Share':>10}{'Expected':>12}{'Observed':>10}"
        )
        for row in data["dept_rows"]:
            lines.append(
                f"   {row['dept']:<8}{row['headcount']:>10}{row['share'] * 100:>9.2f}%"
                f"{row['expected']:>12.2f}{row['observed']:>10}"
            )
        if data["chi2"] is None:
            lines.append("   Test not computed (insufficient winners or departments).")
        else:
            lines.append(
                "   Test: chi-square goodness-of-fit "
                f"(chi2 = {data['chi2']:.4f}, df = {data['df']}, p-value = {data['dept_p']:.4f})"
            )
        if data["small_expected"]:
            lines.append(
                "   Note: some expected counts are below 5; the chi-square approximation "
                "may be unreliable."
            )
        lines.append("")
        lines.append("3) Conclusion")
        if data["flagged"]:
            lines.append(
                "   Result: REVIEW RECOMMENDED - significant deviation detected in: "
                + ", ".join(data["flagged"])
                + f" (alpha = {ALPHA})."
            )
        else:
            lines.append(
                f"   Result: REASONABLE - no statistically significant deviation detected "
                f"(alpha = {ALPHA})."
            )
        lines.append(
            "   Note: prizes using points- or tenure-based weighting intentionally favour "
            "higher values, so deviations in the points test are expected for such prizes."
        )
        return lines

    # ----------------------------------------------------------------- analysis
    def _compute_fairness(self, employees):
        employees = list(employees or [])
        population_size = len(employees)
        scores = [float(e["score"]) for e in employees]
        population_mean = sum(scores) / population_size if population_size else 0.0
        population_sd = self._pstdev(scores, population_mean)

        winners = self._unique_winners()
        winner_count = len(winners)
        flagged = []

        # Test 1: winners' mean points vs overall mean (one-sample z-test, FPC applied).
        winner_mean = None
        mean_z = None
        mean_p = None
        if winner_count >= 2 and population_size >= 2 and population_sd > 0:
            winner_scores = [float(w["score"]) for w in winners]
            winner_mean = sum(winner_scores) / winner_count
            standard_error = population_sd / math.sqrt(winner_count)
            if winner_count < population_size:
                standard_error *= math.sqrt(
                    (population_size - winner_count) / (population_size - 1)
                )
            if standard_error > 0:
                mean_z = (winner_mean - population_mean) / standard_error
                mean_p = _two_sided_z_pvalue(mean_z)
                if mean_p < ALPHA:
                    flagged.append("participation points")
        elif winner_count >= 1 and population_size >= 1:
            winner_mean = sum(float(w["score"]) for w in winners) / winner_count

        # Test 2: department winner ratios vs department proportions (chi-square).
        headcount = Counter(_department(e) for e in employees)
        observed_counts = Counter(_department(w) for w in winners)
        dept_rows = []
        small_expected = False
        for dept in sorted(headcount):
            share = headcount[dept] / population_size if population_size else 0.0
            expected = winner_count * share
            if 0 < expected < 5:
                small_expected = True
            dept_rows.append({
                "dept": dept,
                "headcount": headcount[dept],
                "share": share,
                "expected": expected,
                "observed": observed_counts.get(dept, 0),
            })

        chi2 = None
        df = 0
        dept_p = None
        if winner_count >= 1 and len(headcount) >= 2:
            chi2 = 0.0
            for row in dept_rows:
                if row["expected"] > 0:
                    chi2 += (row["observed"] - row["expected"]) ** 2 / row["expected"]
            df = len(headcount) - 1
            dept_p = chi2_survival(chi2, df)
            if dept_p < ALPHA:
                flagged.append("department distribution")

        return {
            "population_size": population_size,
            "population_mean": population_mean,
            "winner_count": winner_count,
            "winner_mean": winner_mean,
            "mean_z": mean_z,
            "mean_p": mean_p,
            "dept_rows": dept_rows,
            "chi2": chi2,
            "df": df,
            "dept_p": dept_p,
            "small_expected": small_expected,
            "flagged": flagged,
        }

    @staticmethod
    def _pstdev(values, mean):
        if len(values) < 2:
            return 0.0
        variance = sum((v - mean) ** 2 for v in values) / len(values)
        return math.sqrt(variance)
