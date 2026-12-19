"""Result presentation, fairness analysis (Z-test and chi-squared test) and TXT report generation."""
import math
from collections import Counter
from datetime import datetime

from modules.employee_list import department_code
from utils.file_utils import FileUtils

RESET = "\033[0m"
# Position-based colors: First Prize red, Second Prize blue, Third Prize green, others default.
COLOR_BY_POSITION = ["\033[31m", "\033[34m", "\033[32m"]
DEFAULT_COLOR = ""

ROW_FORMAT = "{:<6}{:<16}{:<14}{:<12}{:>10}{:>16}"
ALPHA = 0.05


def _gamma_upper_regularized(a, x):
    """Regularized upper incomplete gamma function Q(a, x), using only the standard library."""
    if x <= 0:
        return 1.0
    log_gamma_a = math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x), then Q = 1 - P
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(-x + a * math.log(x) - log_gamma_a)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction (modified Lentz) for Q(a, x)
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
    q = math.exp(-x + a * math.log(x) - log_gamma_a) * h
    return max(0.0, min(1.0, q))


def chi_square_p_value(statistic, degrees_of_freedom):
    """Upper-tail p-value of the chi-squared distribution."""
    return _gamma_upper_regularized(degrees_of_freedom / 2.0, statistic / 2.0)


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT."""

    def __init__(self):
        self.results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self.results = dict(results) if results else {}

    # ---- helpers ----

    def _color_for(self, position):
        if position < len(COLOR_BY_POSITION):
            return COLOR_BY_POSITION[position]
        return DEFAULT_COLOR

    def _unique_winners(self):
        seen = {}
        for winners in self.results.values():
            for winner in winners:
                seen.setdefault(winner["employee_id"], winner)
        return list(seen.values())

    def _result_lines(self, colored):
        if not self.results:
            return ["No draw results."]
        lines = ["=== Draw Results ==="]
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = self._color_for(position) if colored else DEFAULT_COLOR
            reset = RESET if colored and color else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append("  (Draw terminated: not enough candidates)")
            else:
                lines.append(color + "  " + ROW_FORMAT.format(
                    "No.", "Name", "Employee ID", "Dept", "Points", "Tenure(mo)") + reset)
                for index, winner in enumerate(winners, start=1):
                    lines.append(color + "  " + ROW_FORMAT.format(
                        index,
                        winner["name"],
                        winner["employee_id"],
                        department_code(winner["employee_id"]),
                        winner["score"],
                        winner["tenure"],
                    ) + reset)
            lines.append("")
        return lines

    def compute_fairness(self, employees):
        """Compute Z-test, chi-squared test and department comparison for the winners."""
        total = len(employees)
        winners = self._unique_winners()
        winner_count = len(winners)
        scores = [emp["score"] for emp in employees]
        population_mean = sum(scores) / total if total else 0.0
        population_sd = (
            math.sqrt(sum((x - population_mean) ** 2 for x in scores) / total) if total else 0.0
        )
        stats = {
            "population_mean": population_mean,
            "population_sd": population_sd,
            "winner_count": winner_count,
            "winner_mean": None,
            "z": None,
            "p": None,
            "chi2": None,
            "chi2_df": None,
            "chi2_p": None,
            "departments": [],
            "randomness_pass": None,
        }
        if winner_count > 0:
            winner_mean = sum(w["score"] for w in winners) / winner_count
            stats["winner_mean"] = winner_mean
            if population_sd > 0:
                z = (winner_mean - population_mean) / (population_sd / math.sqrt(winner_count))
                stats["z"] = z
                # Two-sided p-value: 2 * (1 - Phi(|z|)) == erfc(|z| / sqrt(2))
                stats["p"] = math.erfc(abs(z) / math.sqrt(2))

        population_counts = Counter(department_code(emp["employee_id"]) for emp in employees)
        winner_counts = Counter(department_code(w["employee_id"]) for w in winners)
        chi2 = 0.0
        for code in sorted(population_counts):
            headcount = population_counts[code]
            won = winner_counts.get(code, 0)
            ratio = headcount / total if total else 0.0
            expected = winner_count * ratio
            if expected > 0:
                chi2 += (won - expected) ** 2 / expected
            stats["departments"].append({
                "code": code,
                "headcount": headcount,
                "headcount_ratio": ratio,
                "winners": won,
                "winner_ratio": won / winner_count if winner_count else 0.0,
                "expected": expected,
            })

        departments_count = len(population_counts)
        if winner_count > 0 and departments_count > 1:
            df = departments_count - 1
            stats["chi2"] = chi2
            stats["chi2_df"] = df
            stats["chi2_p"] = chi_square_p_value(chi2, df)

        # Randomness verdict: the draw is considered consistent with randomness
        # when neither the Z-test nor the chi-squared test rejects at alpha = 0.05.
        checks = [value for value in (stats["p"], stats["chi2_p"]) if value is not None]
        if checks:
            stats["randomness_pass"] = all(value >= ALPHA for value in checks)
        return stats

    def _fairness_lines(self, employees):
        stats = self.compute_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Total employees: {len(employees)}",
            f"Unique winners: {stats['winner_count']}",
            f"Overall mean points: {stats['population_mean']:.2f} "
            f"(standard deviation {stats['population_sd']:.2f})",
        ]
        if stats["winner_count"] == 0:
            lines.append("No winners to evaluate.")
        else:
            lines.append(f"Winners' mean points: {stats['winner_mean']:.2f}")
            if stats["z"] is None:
                lines.append("Z-test: not applicable (no variance in participation points).")
            else:
                lines.append(
                    f"Z-test (winners' mean vs overall mean): z = {stats['z']:.4f}, "
                    f"p-value = {stats['p']:.4f}"
                )
                if stats["p"] >= ALPHA:
                    lines.append("Z-test conclusion: no significant difference at alpha = 0.05.")
                else:
                    lines.append("Z-test conclusion: significant difference at alpha = 0.05.")
        lines.append("Department comparison:")
        lines.append(f"  {'Dept':<8}{'Headcount':>10}{'Dept %':>10}{'Winners':>10}"
                     f"{'Winner %':>11}{'Expected':>10}")
        for dept in stats["departments"]:
            lines.append(
                f"  {dept['code']:<8}{dept['headcount']:>10}"
                f"{dept['headcount_ratio'] * 100:>9.2f}%"
                f"{dept['winners']:>10}"
                f"{dept['winner_ratio'] * 100:>10.2f}%"
                f"{dept['expected']:>10.2f}"
            )
        if stats["chi2"] is None:
            lines.append("Chi-squared test: not applicable (need winners and at least two departments).")
        else:
            lines.append(
                f"Chi-squared test (department winners vs department proportions): "
                f"chi2 = {stats['chi2']:.4f}, df = {stats['chi2_df']}, "
                f"p-value = {stats['chi2_p']:.4f}"
            )
            if stats["chi2_p"] >= ALPHA:
                lines.append("Chi-squared conclusion: no significant department bias at alpha = 0.05.")
            else:
                lines.append("Chi-squared conclusion: significant department bias at alpha = 0.05.")
        if stats["randomness_pass"] is None:
            lines.append("Randomness verdict: NOT EVALUATED")
        elif stats["randomness_pass"]:
            lines.append("Randomness verdict: PASS (consistent with random selection)")
        else:
            lines.append("Randomness verdict: FAIL (statistical evidence against random selection)")
        return lines

    # ---- public API ----

    def display_results(self):
        """Print results grouped by prize with per-prize colors."""
        print("\n".join(self._result_lines(colored=True)))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full TXT report text (draw results and fairness report)."""
        header = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        body = self._result_lines(colored=False) + self._fairness_lines(employees)
        return "\n".join(header + body) + "\n"

    def save_report(self, employees):
        """Save the TXT report and return its absolute path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.make_timestamped_path("lottery_report")
        return self._file_utils.write_text(path, content)
