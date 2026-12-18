"""Result presentation, fairness testing and TXT report generation."""

import math
import os
from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from utils.file_utils import FileUtils

SIGNIFICANCE_LEVEL = 0.05
ANSI_RESET = "\033[0m"
DEFAULT_COLOR = None
PRIZE_COLORS = {
    "first prize": "31",
    "一等奖": "31",
    "second prize": "34",
    "二等奖": "34",
    "third prize": "32",
    "三等奖": "32",
}
WEIGHT_RULE_LABELS = {
    "equal": "uniform",
    "score": "points-based",
    "tenure": "tenure-based",
}


@dataclass
class StatisticalTest:
    """Result of a statistical test."""

    test_type: str
    statistic: float
    p_value: float

    @property
    def consistent_with_randomness(self):
        return self.p_value > SIGNIFICANCE_LEVEL


# ---------------------------------------------------------- math helpers
def _gamma_p_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(1000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a, x):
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
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def _regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def chi_square_p_value(statistic, degrees_of_freedom):
    """Survival function of the chi-square distribution."""
    if degrees_of_freedom <= 0:
        return 1.0
    return _regularized_gamma_q(degrees_of_freedom / 2.0, statistic / 2.0)


def two_sided_z_p_value(z):
    """Two-sided p-value for a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def _department_of(employee):
    return str(employee["employee_id"])[:2]


class ResultDisplay:
    """Displays draw results, generates fairness reports and saves TXT files."""

    def __init__(self, output_dir="."):
        self._results = {}
        self._output_dir = output_dir
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------- result view
    def show_results(self):
        """Print winners grouped by prize, colored per prize."""
        if os.name == "nt":
            os.system("")  # enable ANSI escape handling on Windows terminals
        print(self.generate_results_text(colored=True))

    def generate_results_text(self, colored=False):
        if not self._results:
            return "No draw results available."
        lines = ["========== Draw Results =========="]
        for prize_name, winners in self._results.items():
            color = self._color_for(prize_name) if colored else None
            header = f"[{prize_name}]"
            if color:
                header = f"\033[{color}m{header}{ANSI_RESET}"
            lines.append(header)
            if not winners:
                lines.append("  (No winners)")
            for index, winner in enumerate(winners, start=1):
                entry = self._format_winner(index, winner)
                if color:
                    entry = f"\033[{color}m{entry}{ANSI_RESET}"
                lines.append(entry)
            lines.append("")
        return "\n".join(lines).rstrip()

    @staticmethod
    def _color_for(prize_name):
        code = PRIZE_COLORS.get(str(prize_name).strip().lower())
        if code is None:
            code = PRIZE_COLORS.get(str(prize_name).strip())
        return code

    @staticmethod
    def _format_winner(index, winner):
        return (
            f"  {index}. {winner['name']} | ID: {winner['employee_id']} | "
            f"Dept: {_department_of(winner)} | Points: {winner['score']} | "
            f"Tenure: {winner['tenure']} months"
        )

    # ------------------------------------------------------- fairness
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print(self._fairness_section(employees))

    def generate_report_content(self, employees):
        """Return the full TXT report content."""
        now = datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now.strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            self.generate_results_text(colored=False),
            "",
            self._fairness_section(employees, now),
        ]
        return "\n".join(lines)

    def save_report(self, employees):
        """Save the TXT report and return its path."""
        content = self.generate_report_content(employees)
        file_name = self._file_utils.build_result_file_name()
        path = self._file_utils.unique_path(os.path.join(self._output_dir, file_name))
        return self._file_utils.write_text(path, content)

    def _unique_winners(self):
        seen = {}
        for winners in self._results.values():
            for winner in winners:
                seen.setdefault(winner["employee_id"], winner)
        return list(seen.values())

    def _fairness_section(self, employees, when=None):
        when = when if when is not None else datetime.now()
        winners = self._unique_winners()
        z_test = self._z_test(employees, winners)
        chi_test = self._chi_square_test(employees, winners)

        lines = [
            "========== Fairness Report ==========",
            f"Generated at: {when.strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total employees: {len(employees)}",
            f"Unique winners: {len(winners)}",
            "",
        ]
        if not employees or not winners:
            lines.append("No winners available for fairness testing.")
            lines.append("")
            lines.append("Overall conclusion: Not applicable")
            lines.append("=" * 38)
            return "\n".join(lines)

        overall_mean = sum(e["score"] for e in employees) / len(employees)
        winners_mean = sum(w["score"] for w in winners) / len(winners)
        lines += [
            "[Z-test] Participation points: winners vs. overall mean",
            f"  Overall mean: {overall_mean:.4f}",
            f"  Winners mean: {winners_mean:.4f}",
            f"  Z statistic: {z_test.statistic:.4f}",
            f"  p-value: {z_test.p_value:.4f}",
            f"  Conclusion: {self._conclusion(z_test)}",
            "",
            "[Chi-square test] Department winner ratio vs. department proportion",
        ]
        lines.append(f"  {'Dept':<8}{'Headcount':>10}{'Expected %':>12}{'Winners':>9}{'Win %':>9}")
        counts = Counter(_department_of(e) for e in employees)
        win_counts = Counter(_department_of(w) for w in winners)
        total = len(employees)
        for code in sorted(counts):
            share = counts[code] / total
            won = win_counts.get(code, 0)
            lines.append(
                f"  {code:<8}{counts[code]:>10}{share * 100:>11.2f}%"
                f"{won:>9}{won / len(winners) * 100:>8.2f}%"
            )
        lines += [
            f"  chi-square (χ²) statistic: {chi_test.statistic:.4f}",
            f"  p-value: {chi_test.p_value:.4f}",
            f"  Conclusion: {self._conclusion(chi_test)}",
            "",
        ]
        overall = z_test.consistent_with_randomness and chi_test.consistent_with_randomness
        lines.append(
            "Overall conclusion: "
            + ("Statistically consistent with randomness" if overall
               else "Not statistically consistent with randomness (review recommended)")
        )
        lines.append("=" * 38)
        return "\n".join(lines)

    @staticmethod
    def _conclusion(test):
        if test.consistent_with_randomness:
            return "Statistically consistent with randomness"
        return "Not statistically consistent with randomness (p <= 0.05)"

    @staticmethod
    def _z_test(employees, winners):
        if not employees or not winners:
            return StatisticalTest("Z-test", 0.0, 1.0)
        scores = [float(e["score"]) for e in employees]
        mean_all = sum(scores) / len(scores)
        variance = sum((x - mean_all) ** 2 for x in scores) / len(scores)
        sigma = math.sqrt(variance)
        winner_mean = sum(float(w["score"]) for w in winners) / len(winners)
        if sigma == 0.0:
            return StatisticalTest("Z-test", 0.0, 1.0)
        standard_error = sigma / math.sqrt(len(winners))
        z = (winner_mean - mean_all) / standard_error
        return StatisticalTest("Z-test", z, two_sided_z_p_value(z))

    @staticmethod
    def _chi_square_test(employees, winners):
        if not employees or not winners:
            return StatisticalTest("Chi-square", 0.0, 1.0)
        total = len(employees)
        counts = Counter(_department_of(e) for e in employees)
        win_counts = Counter(_department_of(w) for w in winners)
        n_winners = len(winners)
        chi = 0.0
        for code, count in counts.items():
            expected = n_winners * count / total
            observed = win_counts.get(code, 0)
            chi += (observed - expected) ** 2 / expected
        degrees = len(counts) - 1
        return StatisticalTest("Chi-square", chi, chi_square_p_value(chi, degrees))
