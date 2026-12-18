"""Result presentation, fairness verification and report saving."""

import math
import os
from datetime import datetime

from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # 1st red, 2nd blue, 3rd green
SIGNIFICANCE_LEVEL = 0.05

_GAMMA_EPS = 3e-14
_GAMMA_FPMIN = 1e-300
_GAMMA_MAX_ITER = 500


# ------------------------------------------------------------ statistics utils
def _gamma_p_series(a: float, x: float) -> float:
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_GAMMA_MAX_ITER):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _GAMMA_EPS:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a: float, x: float) -> float:
    b = x + 1.0 - a
    c = 1.0 / _GAMMA_FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _GAMMA_MAX_ITER + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _GAMMA_FPMIN:
            d = _GAMMA_FPMIN
        c = b + an / c
        if abs(c) < _GAMMA_FPMIN:
            c = _GAMMA_FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _GAMMA_EPS:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def _regularized_gamma_q(a: float, x: float) -> float:
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def chi_square_p_value(chi2: float, df: int) -> float:
    """Survival function of the chi-square distribution."""
    p = _regularized_gamma_q(df / 2.0, chi2 / 2.0)
    return min(max(p, 0.0), 1.0)


def _verdict(p_value: float | None) -> str:
    if p_value is None:
        return "Not applicable"
    if p_value > SIGNIFICANCE_LEVEL:
        return "Statistically consistent with randomness"
    return "Not statistically consistent with randomness (p <= 0.05)"


# ------------------------------------------------------------------ display
class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self):
        self.results: dict[str, list[dict]] = {}
        self.file_utils = FileUtils()

    def set_results(self, results) -> None:
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self.results = {name: list(winners) for name, winners in (results or {}).items()}

    @staticmethod
    def _department_of(employee_id: str) -> str:
        return employee_id[:2]

    def _format_winner(self, index: int, employee: dict) -> str:
        dept = self._department_of(employee["employee_id"])
        return (
            f"{index}. {employee['name']} | ID: {employee['employee_id']} | "
            f"Dept: {dept} | Points: {employee['score']} | "
            f"Tenure: {employee['tenure']} months"
        )

    def _group_lines(self) -> list[tuple[int, str]]:
        """Return (prize_position, text) pairs describing grouped winners."""
        lines: list[tuple[int, str]] = []
        for position, (name, winners) in enumerate(self.results.items()):
            lines.append((position, f"--- {name} ({len(winners)} winner(s)) ---"))
            if not winners:
                lines.append((position, "  (No winners: draw terminated or no candidates)"))
            for index, employee in enumerate(winners, 1):
                lines.append((position, "  " + self._format_winner(index, employee)))
        return lines

    def display_results(self, use_color: bool = True) -> None:
        """Print winners grouped by prize with per-prize colors."""
        if not self.results:
            print("No draw results available yet.")
            return
        print("=== Draw Results ===")
        for position, text in self._group_lines():
            if use_color and position < len(PRIZE_COLORS):
                print(f"{PRIZE_COLORS[position]}{text}{ANSI_RESET}")
            else:
                print(text)
        print()

    def display_fairness_report(self, employees: list[dict]) -> None:
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees: list[dict]) -> str:
        """Return the full TXT report content (results + fairness report)."""
        lines = [
            "=" * 60,
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "=" * 60,
            "",
            "=== Draw Results ===",
        ]
        if not self.results:
            lines.append("No draw results available.")
        for _, text in self._group_lines():
            lines.append(text)
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: list[dict]) -> str:
        """Save the TXT report in the current directory and return its path."""
        content = self.generate_report_content(employees)
        path = os.path.join(os.getcwd(), self.file_utils.build_result_filename())
        return self.file_utils.write_text(path, content)

    # ----------------------------------------------------------- fairness logic
    def _all_winners(self) -> list[dict]:
        winners: list[dict] = []
        for prize_winners in self.results.values():
            winners.extend(prize_winners)
        return winners

    def _fairness_lines(self, employees: list[dict]) -> list[str]:
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._all_winners()
        if not winners:
            lines.append("No winners to analyze.")
            return lines

        # Z-test: winners' mean participation points vs overall mean
        population_scores = [float(e["score"]) for e in employees]
        n_pop = len(population_scores)
        mu = sum(population_scores) / n_pop
        sigma = math.sqrt(sum((x - mu) ** 2 for x in population_scores) / n_pop)

        winner_scores = [float(w["score"]) for w in winners]
        n_win = len(winner_scores)
        win_mean = sum(winner_scores) / n_win

        if sigma == 0:
            z_stat = 0.0 if abs(win_mean - mu) < 1e-12 else math.inf
        else:
            z_stat = (win_mean - mu) / (sigma / math.sqrt(n_win))
        p_z = 1.0 if z_stat == 0 else math.erfc(abs(z_stat) / math.sqrt(2.0))

        lines.append("")
        lines.append("[1] Z-test: mean participation points of winners vs overall mean")
        lines.append(f"  Overall mean points: {mu:.2f} (N={n_pop})")
        lines.append(f"  Winners mean points: {win_mean:.2f} (n={n_win})")
        lines.append(f"  Z = {z_stat:.4f}, p-value = {p_z:.4f}")
        lines.append(f"  Result: {_verdict(p_z)}")

        # Chi-square test: department winner ratios vs department proportions
        dept_population: dict[str, int] = {}
        for employee in employees:
            dept = self._department_of(employee["employee_id"])
            dept_population[dept] = dept_population.get(dept, 0) + 1

        dept_winners: dict[str, int] = {}
        for winner in winners:
            dept = self._department_of(winner["employee_id"])
            dept_winners[dept] = dept_winners.get(dept, 0) + 1

        chi2 = 0.0
        categories = 0
        low_expected = False
        rows = []
        for dept in sorted(dept_population):
            pop_count = dept_population[dept]
            observed = dept_winners.get(dept, 0)
            expected = n_win * pop_count / n_pop
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
                categories += 1
            if expected < 5:
                low_expected = True
            rows.append(
                f"  Dept {dept}: observed={observed}, expected={expected:.2f}, "
                f"winner ratio={observed / n_win:.2%}, population ratio={pop_count / n_pop:.2%}"
            )

        df = categories - 1
        lines.append("")
        lines.append("[2] Chi-square test: department winner ratios vs department proportions")
        lines.extend(rows)
        if df < 1:
            lines.append("  Chi-square value: N/A, p-value: N/A (fewer than two departments)")
            lines.append(f"  Result: {_verdict(None)}")
        else:
            p_chi = chi_square_p_value(chi2, df)
            lines.append(f"  Chi-square = {chi2:.4f} (df={df}), p-value = {p_chi:.4f}")
            lines.append(f"  Result: {_verdict(p_chi)}")
        if low_expected:
            lines.append("  Note: some expected counts are below 5; chi-square results may be approximate.")

        return lines
