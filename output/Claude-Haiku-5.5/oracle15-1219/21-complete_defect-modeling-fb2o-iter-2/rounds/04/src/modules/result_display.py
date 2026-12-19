"""Result presentation, fairness analysis and TXT report export."""

import math
import os
import statistics
from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from utils.file_utils import FileUtils


@dataclass
class DepartmentRow:
    code: str
    headcount: int
    headcount_ratio: float
    expected_winners: float
    winner_count: int
    winner_ratio: float


@dataclass
class FairnessReport:
    winner_count: int
    winner_mean_points: float
    overall_mean_points: float
    z_score: float
    z_p_value: float
    z_mark: str
    chi_square: float
    chi_square_df: int
    chi_square_p_value: float
    chi_square_mark: str
    randomness_mark: str
    verdict: str
    department_rows: list
    generated_at: datetime


def _regularized_gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x), then Q = 1 - P
        term = 1.0 / a
        total = term
        ap = a
        for _ in range(1000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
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
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def _chi_square_p_value(chi_square: float, df: int) -> float:
    """Survival function of the chi-squared distribution."""
    if df <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, chi_square / 2.0)


class ResultDisplay:
    """Displays draw results and produces fairness reports.

    results: {prize name: [employee dicts]} in draw order. Colours follow the
    draw order: first prize red, second blue, third green, others default.
    """

    COLOR_CODES = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}
    RESET = "\033[0m"
    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self):
        self.results = {}
        self._file_utils = FileUtils()

    def set_results(self, results) -> None:
        self.results = dict(results) if results else {}

    # ------------------------------------------------------------------
    # Draw results
    # ------------------------------------------------------------------
    @staticmethod
    def department_code(employee_id: str) -> str:
        return employee_id[:2]

    def display_results(self, use_color: bool = True) -> None:
        if not self.results:
            print("暂无抽奖结果。")
            return
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = self.COLOR_CODES.get(position, "") if use_color else ""
            reset = self.RESET if color else ""
            print(f"{color}=== {prize_name} ({len(winners)} 人) ==={reset}")
            if not winners:
                print(f"{color}  （无中奖者）{reset}")
            for index, winner in enumerate(winners, start=1):
                print(
                    f"{color}  {index}. 姓名: {winner['name']}  工号: {winner['employee_id']}  "
                    f"部门: {self.department_code(winner['employee_id'])}  "
                    f"积分: {winner['score']}  在职月数: {winner['tenure']}{reset}"
                )
            print()

    # ------------------------------------------------------------------
    # Fairness analysis
    # ------------------------------------------------------------------
    def _unique_winners(self) -> list:
        seen = set()
        unique = []
        for winners in self.results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def build_fairness_report(self, employees):
        """Compute the fairness report, or None if there is nothing to evaluate."""
        winners = self._unique_winners()
        if not employees or not winners:
            return None

        alpha = self.SIGNIFICANCE_LEVEL

        # Z-test: winners' mean participation points vs overall mean
        population = [e["score"] for e in employees]
        overall_mean = statistics.fmean(population)
        winner_scores = [w["score"] for w in winners]
        winner_mean = statistics.fmean(winner_scores)
        n = len(winner_scores)

        sigma = statistics.pstdev(population)
        if sigma == 0:
            z_score = 0.0
        else:
            standard_error = sigma / math.sqrt(n)
            z_score = (winner_mean - overall_mean) / standard_error
        z_p_value = math.erfc(abs(z_score) / math.sqrt(2))
        z_mark = "PASS" if z_p_value >= alpha else "FAIL"

        # Department-wise winner ratio vs department proportion (chi-squared GOF)
        total = len(employees)
        headcounts = Counter(self.department_code(e["employee_id"]) for e in employees)
        winner_counts = Counter(self.department_code(w["employee_id"]) for w in winners)
        rows = []
        chi_square = 0.0
        effective_departments = 0
        for code in sorted(headcounts):
            headcount = headcounts[code]
            ratio = headcount / total
            expected = n * ratio
            winner_count = winner_counts.get(code, 0)
            if expected > 0:
                chi_square += (winner_count - expected) ** 2 / expected
                effective_departments += 1
            rows.append(
                DepartmentRow(
                    code=code,
                    headcount=headcount,
                    headcount_ratio=ratio,
                    expected_winners=expected,
                    winner_count=winner_count,
                    winner_ratio=winner_count / n,
                )
            )
        chi_df = max(effective_departments - 1, 0)
        chi_p_value = _chi_square_p_value(chi_square, chi_df) if chi_df > 0 else 1.0
        chi_mark = "PASS" if chi_p_value >= alpha else "FAIL"

        randomness_mark = "PASS" if (z_mark == "PASS" and chi_mark == "PASS") else "FAIL"
        if randomness_mark == "PASS":
            verdict = "PASS - no statistically significant evidence of unfairness"
        else:
            verdict = "FAIL - statistically significant deviation detected"

        return FairnessReport(
            winner_count=n,
            winner_mean_points=winner_mean,
            overall_mean_points=overall_mean,
            z_score=z_score,
            z_p_value=z_p_value,
            z_mark=z_mark,
            chi_square=chi_square,
            chi_square_df=chi_df,
            chi_square_p_value=chi_p_value,
            chi_square_mark=chi_mark,
            randomness_mark=randomness_mark,
            verdict=verdict,
            department_rows=rows,
            generated_at=datetime.now(),
        )

    def randomness_mark(self, employees) -> str:
        """Automatic randomness mark: 'PASS', 'FAIL', or 'N/A' when nothing to evaluate."""
        report = self.build_fairness_report(employees)
        if report is None:
            return "N/A"
        return report.randomness_mark

    def _fairness_lines(self, report: FairnessReport) -> list:
        alpha = self.SIGNIFICANCE_LEVEL
        lines = [
            f"Winners evaluated (unique): {report.winner_count}",
            "",
            "[Z-test: mean participation points of winners vs overall mean]",
            f"Mean participation points - winners: {report.winner_mean_points:.4f}",
            f"Mean participation points - overall: {report.overall_mean_points:.4f}",
            f"Z-score: {report.z_score:.4f}",
            f"P-value (two-tailed): {report.z_p_value:.6f}",
            f"Z-test mark (alpha={alpha}): {report.z_mark}",
            "",
            "[Chi-squared test: department winner ratios vs department proportions]",
            f"Chi-squared statistic: {report.chi_square:.4f}",
            f"Degrees of freedom: {report.chi_square_df}",
            f"P-value: {report.chi_square_p_value:.6f}",
            f"Chi-squared mark (alpha={alpha}): {report.chi_square_mark}",
            "",
            f"Randomness mark: {report.randomness_mark}",
            f"Randomness verdict: {report.verdict}",
            "",
            "Department analysis (department = first 2 digits of employee ID):",
            f"{'Dept':<8}{'Headcount':>10}{'Headcount %':>14}{'Expected':>10}"
            f"{'Winners':>10}{'Winner %':>12}",
        ]
        for row in report.department_rows:
            lines.append(
                f"{row.code:<8}{row.headcount:>10}{row.headcount_ratio * 100:>13.2f}%"
                f"{row.expected_winners:>10.2f}{row.winner_count:>10}"
                f"{row.winner_ratio * 100:>11.2f}%"
            )
        return lines

    def display_fairness_report(self, employees) -> None:
        report = self.build_fairness_report(employees)
        print("=== Fairness Report ===")
        if report is None:
            print("No winners to evaluate.")
            return
        print(f"Generated at: {report.generated_at.strftime('%Y-%m-%d %H:%M:%S')}")
        for line in self._fairness_lines(report):
            print(line)

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------
    def generate_report_content(self, employees) -> str:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {now}",
            "Weighted sampling algorithm: A-Res",
            "",
            "=== Draw Results ===",
        ]
        if not self.results:
            lines.append("No draw results.")
        for prize_name, winners in self.results.items():
            lines.append(f"[{prize_name}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners)")
            for index, winner in enumerate(winners, start=1):
                lines.append(
                    f"  {index}. Name: {winner['name']} | ID: {winner['employee_id']} | "
                    f"Department: {self.department_code(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure (months): {winner['tenure']}"
                )
            lines.append("")

        lines.append("=== Fairness Report ===")
        report = self.build_fairness_report(employees)
        if report is None:
            lines.append("No winners to evaluate.")
        else:
            lines.extend(self._fairness_lines(report))
        return "\n".join(lines) + "\n"

    def _unique_report_path(self) -> str:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"lottery_results_{timestamp}"
        path = f"{base}.txt"
        counter = 1
        while os.path.exists(path):
            path = f"{base}_{counter}.txt"
            counter += 1
        return path

    def save_report(self, employees) -> str:
        content = self.generate_report_content(employees)
        path = self._unique_report_path()
        return self._file_utils.write_text(path, content)
