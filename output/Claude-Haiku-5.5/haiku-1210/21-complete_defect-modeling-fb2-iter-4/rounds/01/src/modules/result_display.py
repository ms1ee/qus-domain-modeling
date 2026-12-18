"""Result presentation, fairness analysis and TXT report generation."""

import math
import statistics
from collections import Counter

from modules.employee_manager import get_department
from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
DEFAULT_COLOR = ""
SIGNIFICANCE_LEVEL = 0.05


def _gammaincc(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x), standard library only."""
    if x <= 0.0:
        return 1.0
    eps = 1e-14
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series representation of P(a, x); Q = 1 - P.
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(10000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * eps:
                break
        p_value = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p_value))
    # Continued fraction (modified Lentz) for Q(a, x).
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
        if abs(delta - 1.0) < eps:
            break
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_squared_p_value(statistic: float, degrees_of_freedom: int) -> float:
    """Survival function of the chi-squared distribution."""
    if degrees_of_freedom <= 0:
        return 1.0
    return _gammaincc(degrees_of_freedom / 2.0, statistic / 2.0)


class ResultDisplay:
    """Displays draw results and fairness reports; saves TXT reports."""

    def __init__(self) -> None:
        self.results: dict[str, list[dict]] = {}
        self.file_utils = FileUtils()

    def set_results(self, results: dict) -> None:
        """Store results returned by LotteryEngine.execute_lottery."""
        self.results = {name: list(winners) for name, winners in results.items()}

    # ---------------------------------------------------------- draw results
    def display_results(self) -> None:
        """Print winners grouped by prize with colors for the first three prizes."""
        print("\n".join(self._result_lines(use_color=True)))

    def _result_lines(self, use_color: bool) -> list[str]:
        if not self.results:
            return ["No draw results available."]
        lines = ["=== Draw Results ==="]
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = self._color_for(position) if use_color else DEFAULT_COLOR
            reset = RESET_COLOR if (use_color and color) else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  No winners.{reset}")
                continue
            for index, employee in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {index}. Name: {employee['name']} | ID: {employee['employee_id']} | "
                    f"Dept: {get_department(employee['employee_id'])} | "
                    f"Points: {employee['score']} | Tenure (months): {employee['tenure']}{reset}"
                )
        return lines

    @staticmethod
    def _color_for(position: int) -> str:
        if position < len(PRIZE_COLORS):
            return PRIZE_COLORS[position]
        return DEFAULT_COLOR

    # -------------------------------------------------------------- fairness
    def compute_fairness(self, employees: list[dict]) -> dict:
        """Z-test on participation points and chi-squared test on department winners."""
        if not employees:
            return {"valid": False, "reason": "No employees available."}

        winner_entries = [w for winners in self.results.values() for w in winners]
        if not winner_entries:
            return {"valid": False, "reason": "No winners to analyze."}

        # Z-test: mean participation points of winners vs. overall mean.
        scores = [e["score"] for e in employees]
        population_mean = statistics.fmean(scores)
        population_std = statistics.pstdev(scores)

        winner_scores = [w["score"] for w in winner_entries]
        winner_mean = statistics.fmean(winner_scores)
        n = len(winner_scores)

        if population_std == 0:
            z_score = 0.0
            z_p_value = 1.0
        else:
            z_score = (winner_mean - population_mean) / (population_std / math.sqrt(n))
            z_p_value = math.erfc(abs(z_score) / math.sqrt(2))

        # Department-wise winner ratios vs. department proportions.
        total_employees = len(employees)
        dept_counts = Counter(get_department(e["employee_id"]) for e in employees)
        winner_dept_counts = Counter(get_department(w["employee_id"]) for w in winner_entries)

        department_rows = []
        chi_squared = 0.0
        for code in sorted(dept_counts):
            proportion = dept_counts[code] / total_employees
            expected = n * proportion
            observed = winner_dept_counts[code]
            winner_ratio = observed / n
            department_rows.append((code, winner_ratio, proportion, observed, expected))
            if expected > 0:
                chi_squared += (observed - expected) ** 2 / expected

        categories_with_expectation = sum(1 for row in department_rows if row[4] > 0)
        degrees_of_freedom = max(categories_with_expectation - 1, 0)
        if degrees_of_freedom == 0:
            chi_p_value = 1.0
        else:
            chi_p_value = chi_squared_p_value(chi_squared, degrees_of_freedom)

        return {
            "valid": True,
            "winner_count": n,
            "winner_mean": winner_mean,
            "population_mean": population_mean,
            "population_std": population_std,
            "z_score": z_score,
            "p_value": z_p_value,
            "chi_squared": chi_squared,
            "degrees_of_freedom": degrees_of_freedom,
            "chi_p_value": chi_p_value,
            "departments": department_rows,
        }

    def _fairness_lines(self, employees: list[dict]) -> list[str]:
        stats = self.compute_fairness(employees)
        lines = ["=== Fairness Report ==="]
        if not stats["valid"]:
            lines.append(f"Fairness analysis unavailable: {stats['reason']}")
            return lines

        lines.append("1) Z-test: participation points of winners vs. overall mean")
        lines.append(f"   Number of winners       : {stats['winner_count']}")
        lines.append(f"   Mean points of winners  : {stats['winner_mean']:.4f}")
        lines.append(f"   Overall mean points     : {stats['population_mean']:.4f}")
        lines.append(f"   Overall std deviation   : {stats['population_std']:.4f}")
        lines.append(f"   Z-score                 : {stats['z_score']:.4f}")
        lines.append(f"   P-value (two-sided)     : {stats['p_value']:.4f}")
        if stats["p_value"] < SIGNIFICANCE_LEVEL:
            lines.append("   Conclusion: Winners' points differ significantly from the overall mean (p < 0.05).")
        else:
            lines.append("   Conclusion: No significant difference from the overall mean (p >= 0.05).")

        lines.append("2) Chi-squared test: department winners vs. department proportions")
        lines.append(f"   Chi-squared statistic   : {stats['chi_squared']:.4f}")
        lines.append(f"   Degrees of freedom      : {stats['degrees_of_freedom']}")
        lines.append(f"   P-value                 : {stats['chi_p_value']:.4f}")
        if stats["degrees_of_freedom"] == 0:
            lines.append("   Conclusion: Not enough departments to run the chi-squared test.")
        elif stats["chi_p_value"] < SIGNIFICANCE_LEVEL:
            lines.append("   Conclusion: Winner distribution across departments differs significantly (p < 0.05).")
        else:
            lines.append("   Conclusion: No significant difference in department distribution (p >= 0.05).")

        lines.append("3) Department winner ratio vs. department proportion")
        lines.append("   Dept | Winner ratio | Dept proportion | Winners | Expected")
        for code, winner_ratio, proportion, observed, expected in stats["departments"]:
            lines.append(
                f"   {code:>4} | {winner_ratio * 100:>11.2f}% | {proportion * 100:>14.2f}% | "
                f"{observed:>7} | {expected:>8.2f}"
            )
        return lines

    def display_fairness_report(self, employees: list[dict]) -> None:
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    # ------------------------------------------------------------- TXT output
    def generate_report_content(self, employees: list[dict]) -> str:
        """Full TXT content: draw results followed by the fairness report."""
        parts = [
            "Cheng Qingdao District 1 Lottery Report",
            "=" * 40,
            "",
            *self._result_lines(use_color=False),
            "",
            *self._fairness_lines(employees),
            "",
        ]
        return "\n".join(parts)

    def save_report(self, employees: list[dict]) -> str:
        """Save the report as lottery_report_YYYYMMDD_HHMMSS.txt and return its absolute path."""
        content = self.generate_report_content(employees)
        filename = self.file_utils.build_timestamped_name("lottery_report")
        return self.file_utils.write_new_text(filename, content)
