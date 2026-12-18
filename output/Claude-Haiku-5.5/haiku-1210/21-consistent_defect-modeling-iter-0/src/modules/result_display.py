"""Result visualization, fairness testing and report generation."""

import math
import os
from collections import Counter
from datetime import datetime
from statistics import mean, stdev

from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
# First Prize: red, Second Prize: blue, Third Prize: green, others: default.
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")
SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Statistically inconsistent with randomness (p <= 0.05)"


def _gammaincc(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0 or x < 0:
        raise ValueError("invalid arguments for incomplete gamma")
    if x == 0:
        return 1.0
    eps = 3e-14
    fpmin = 1e-300
    max_iter = 1000
    gln = math.lgamma(a)
    if x < a + 1.0:
        # Series representation for P(a, x), then Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(max_iter):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * eps:
                break
        p_value = total * math.exp(-x + a * math.log(x) - gln)
        return max(0.0, 1.0 - p_value)
    # Continued fraction for Q(a, x) (modified Lentz's method).
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, max_iter + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return math.exp(-x + a * math.log(x) - gln) * h


def _chi2_sf(x: float, df: int) -> float:
    """Survival function (p-value) of the chi-square distribution."""
    return _gammaincc(df / 2.0, x / 2.0)


def _verdict(p_value: float) -> str:
    return CONSISTENT_TEXT if p_value > SIGNIFICANCE_LEVEL else INCONSISTENT_TEXT


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """results: as returned by LotteryEngine.execute_lottery."""
        self._results = dict(results or {})

    def display_results(self, use_color: bool = True):
        """Print winners grouped by prize with colors per prize rank."""
        if not self._results:
            print("No draw results available.")
            return
        for rank, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[rank] if use_color and rank < len(PRIZE_COLORS) else ""
            header = f"=== {prize_name} ({len(winners)}) ==="
            print(self._colorize(header, color))
            if not winners:
                print("  (no winners - draw terminated)")
            for index, emp in enumerate(winners, start=1):
                line = self._format_winner(index, emp)
                print(self._colorize(line, color))
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees) -> str:
        """Text content of the TXT result file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Employee count: {len(employees)}",
            "",
        ]
        if not self._results:
            lines.append("No draw results available.")
        else:
            lines.append("== Draw Results ==")
            for prize_name, winners in self._results.items():
                lines.append(f"[{prize_name}] ({len(winners)})")
                if not winners:
                    lines.append("  (no winners - draw terminated)")
                for index, emp in enumerate(winners, start=1):
                    lines.append("  " + self._format_winner(index, emp))
                lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        """Save the TXT report to the current directory and return its path."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.build_result_filename(datetime.now())
        return self._file_utils.write_text(os.path.join(os.getcwd(), filename), content)

    # ----- helpers -----

    def _unique_winners(self) -> list:
        seen = set()
        unique = []
        for winners in self._results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    @staticmethod
    def _format_winner(index: int, emp: dict) -> str:
        return (f"{index:>3}. {emp['name']} | ID {emp['employee_id']} | "
                f"Dept {emp['employee_id'][:2]} | Points {emp['score']} | "
                f"Tenure {emp['tenure']} months")

    @staticmethod
    def _colorize(text: str, color: str) -> str:
        if not color:
            return text
        return f"{color}{text}{RESET_COLOR}"

    def compute_fairness(self, employees) -> dict:
        winners = self._unique_winners()
        n = len(winners)
        total_n = len(employees)

        # Z-test: mean participation points of winners vs overall mean.
        pop_scores = [float(e["score"]) for e in employees]
        pop_mean = mean(pop_scores) if pop_scores else 0.0
        pop_sd = stdev(pop_scores) if total_n > 1 else 0.0
        winner_mean = mean([float(e["score"]) for e in winners]) if winners else 0.0
        if n == 0 or pop_sd == 0:
            z_score = 0.0
            z_p = 1.0
        else:
            z_score = (winner_mean - pop_mean) / (pop_sd / math.sqrt(n))
            z_p = math.erfc(abs(z_score) / math.sqrt(2.0))

        # Chi-square: department winner ratios vs department proportions.
        headcount = Counter(e["employee_id"][:2] for e in employees)
        observed = Counter(w["employee_id"][:2] for w in winners)
        rows = []
        chi_square = 0.0
        for dept in sorted(headcount):
            expected = n * headcount[dept] / total_n if total_n else 0.0
            obs = observed.get(dept, 0)
            rows.append((dept, headcount[dept], expected, obs))
            if expected > 0:
                chi_square += (obs - expected) ** 2 / expected
        df = len(headcount) - 1
        if n == 0 or df <= 0:
            chi_square = 0.0
            chi_p = 1.0
        else:
            chi_p = _chi2_sf(chi_square, df)

        return {
            "winner_count": n,
            "population_mean": pop_mean,
            "winner_mean": winner_mean,
            "z_score": z_score,
            "z_p_value": z_p,
            "department_rows": rows,
            "chi_square": chi_square,
            "degrees_of_freedom": df,
            "chi_p_value": chi_p,
            "mean_consistent": z_p > SIGNIFICANCE_LEVEL,
            "department_consistent": chi_p > SIGNIFICANCE_LEVEL,
        }

    def _fairness_lines(self, employees) -> list:
        f = self.compute_fairness(employees)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Unique winners: {f['winner_count']}",
            "",
        ]
        if f["winner_count"] == 0:
            lines.append("No winners were drawn; fairness tests were skipped.")
            return lines

        lines.extend([
            "[1] Participation points: mean comparison (Z-test)",
            f"    Overall mean points: {f['population_mean']:.2f}",
            f"    Winners mean points: {f['winner_mean']:.2f}",
            f"    Z-score: {f['z_score']:.4f}",
            f"    p-value: {f['z_p_value']:.4f}",
            f"    Result: {_verdict(f['z_p_value'])}",
            "",
            "[2] Department representation (Chi-square test)",
            f"    {'Dept':<6}{'Headcount':>10}{'Expected':>12}{'Observed':>10}",
        ])
        for dept, headcount, expected, observed in f["department_rows"]:
            lines.append(f"    {dept:<6}{headcount:>10}{expected:>12.2f}{observed:>10}")
        lines.extend([
            f"    Chi-square value: {f['chi_square']:.4f}",
            f"    Degrees of freedom: {f['degrees_of_freedom']}",
            f"    p-value: {f['chi_p_value']:.4f}",
            f"    Result: {_verdict(f['chi_p_value'])}",
            "",
        ])
        if f["mean_consistent"] and f["department_consistent"]:
            overall = CONSISTENT_TEXT
        else:
            overall = INCONSISTENT_TEXT
        lines.append(f"Overall conclusion: {overall}")
        return lines
