"""Result presentation, fairness testing and report generation."""

import math
from collections import Counter
from datetime import datetime
from statistics import mean, pstdev

from utils.file_utils import FileUtils


PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
RESET_COLOR = "\033[0m"
SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Not statistically consistent with randomness (p <= 0.05)"


def _department(employee: dict) -> str:
    return str(employee.get("department") or str(employee["employee_id"])[:2])


def _normal_two_tailed_p(z: float) -> float:
    """Two-tailed p-value of a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def _regularized_gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x)
        term = 1.0 / a
        total = term
        ap = a
        for _ in range(10000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p)
    # Continued fraction (modified Lentz) for Q(a, x)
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
        if abs(delta - 1.0) < 1e-14:
            break
    return min(1.0, math.exp(log_prefix) * h)


def _chi_square_p_value(chi2: float, df: int) -> float:
    if df <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, chi2 / 2.0)


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self):
        self._results: dict[str, list[dict]] = {}
        self._file_utils = FileUtils()

    def set_results(self, results) -> None:
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self) -> bool:
        return bool(self._results)

    def display_results(self) -> None:
        """Print winners grouped by prize with colors (First red, Second blue, Third green)."""
        for line in self._result_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees) -> None:
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees) -> str:
        """Return the plain-text content of the results file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        """Save results and fairness report to LotteryResults_YYYYMMDD_HHMMSS.txt."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.generate_result_filename()
        return self._file_utils.write_text(filename, content)

    # ----- result listing -------------------------------------------------

    def _result_lines(self, colored: bool) -> list[str]:
        if not self._results:
            return ["No draw results available."]

        header = (
            f"{'No.':<6}{'Name':<16}{'Employee ID':<14}"
            f"{'Department':<12}{'Points':<10}{'Tenure(m)':<10}"
        )
        lines: list[str] = []
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if colored and index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            group = [f"=== {prize_name} ({len(winners)} winner(s)) ==="]
            if not winners:
                group.append("  No winners (draw terminated or no eligible candidates).")
            else:
                group.append(header)
                for position, winner in enumerate(winners, start=1):
                    group.append(
                        f"{position:<6}{str(winner['name']):<16}"
                        f"{str(winner['employee_id']):<14}{_department(winner):<12}"
                        f"{str(winner['score']):<10}{str(winner['tenure']):<10}"
                    )
            lines.extend(f"{color}{text}{reset}" if color else text for text in group)
            lines.append("")
        return lines

    def _all_winners(self) -> list[dict]:
        winners: list[dict] = []
        for prize_winners in self._results.values():
            winners.extend(prize_winners)
        return winners

    # ----- fairness report ------------------------------------------------

    def _fairness_lines(self, employees) -> list[str]:
        employees = list(employees or [])
        lines = ["=" * 60, "Fairness Report", "=" * 60]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._all_winners()
        if not winners:
            lines.append("No winners available for analysis.")
            return lines

        # Z-test: mean participation points of winners vs overall mean
        all_scores = [float(emp["score"]) for emp in employees]
        population_mean = mean(all_scores)
        population_sd = pstdev(all_scores)
        winner_scores = [float(w["score"]) for w in winners]
        n = len(winner_scores)
        winner_mean = mean(winner_scores)
        if population_sd == 0:
            z_stat = 0.0
            z_p = 1.0
        else:
            z_stat = (winner_mean - population_mean) / (population_sd / math.sqrt(n))
            z_p = _normal_two_tailed_p(z_stat)

        lines.append("[1] Z-test: mean participation points of winners vs overall mean")
        lines.append(f"    Overall mean points : {population_mean:.4f}")
        lines.append(f"    Winners' mean points: {winner_mean:.4f} (n = {n})")
        lines.append(f"    Z statistic         : {z_stat:.4f}")
        lines.append(f"    p-value             : {z_p:.4f}")
        lines.append(f"    Result              : {self._verdict(z_p)}")
        lines.append("")

        # Chi-square: department winner ratios vs department proportions
        total_employees = len(employees)
        total_winners = len(winners)
        dept_totals = Counter(_department(emp) for emp in employees)
        dept_wins = Counter(_department(w) for w in winners)

        chi2 = 0.0
        ratio_lines = []
        for dept in sorted(dept_totals):
            share = dept_totals[dept] / total_employees
            expected = total_winners * share
            observed = dept_wins.get(dept, 0)
            chi2 += (observed - expected) ** 2 / expected
            ratio_lines.append(
                f"    Dept {dept}: proportion {share * 100:6.2f}% | "
                f"winner ratio {observed / total_winners * 100:6.2f}% "
                f"({observed}/{total_winners})"
            )
        df = len(dept_totals) - 1
        chi_p = _chi_square_p_value(chi2, df)

        lines.append("[2] Chi-square test: department winner ratios vs department proportions")
        lines.extend(ratio_lines)
        lines.append(f"    Chi-square (χ²)     : {chi2:.4f}")
        lines.append(f"    Degrees of freedom  : {df}")
        lines.append(f"    p-value             : {chi_p:.4f}")
        lines.append(f"    Result              : {self._verdict(chi_p)}")
        lines.append("")

        overall = (
            CONSISTENT_TEXT
            if z_p > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL
            else INCONSISTENT_TEXT
        )
        lines.append(f"Overall conclusion: {overall}")
        lines.append("=" * 60)
        return lines

    @staticmethod
    def _verdict(p_value: float) -> str:
        return CONSISTENT_TEXT if p_value > SIGNIFICANCE_LEVEL else INCONSISTENT_TEXT
