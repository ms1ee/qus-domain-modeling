"""Result presentation, fairness report generation and TXT export."""

from datetime import datetime
from typing import Optional

from modules.employee_manager import EmployeeManager
from modules.statistics_tests import chi_square_test, mean, z_test_mean
from utils.console import colorize
from utils.file_utils import FileUtils

ALPHA = 0.05
POSITION_COLORS = ("red", "blue", "green")  # First, Second, Third; others default


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them to TXT."""

    def __init__(self, file_utils: Optional[FileUtils] = None):
        self._file_utils = file_utils or FileUtils()
        self._results: dict[str, list[dict]] = {}

    def set_results(self, results: dict) -> None:
        """Store results as returned by LotteryEngine.execute_lottery (order preserved)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self) -> bool:
        return bool(self._results)

    # ------------------------------------------------------------ results
    def _result_lines(self, colored: bool) -> list[str]:
        lines = ["=== Draw Results ==="]
        for position, (prize_name, winners) in enumerate(self._results.items(), start=1):
            color = POSITION_COLORS[position - 1] if position <= len(POSITION_COLORS) else "default"
            header = f"--- {prize_name} ({len(winners)} winner(s)) ---"
            lines.append(colorize(header, color) if colored else header)
            if not winners:
                lines.append("  (no winners: draw terminated or not enough candidates)")
            for index, employee in enumerate(winners, start=1):
                row = (
                    f"  {index}. {employee['name']} | ID: {employee['employee_id']} | "
                    f"Dept: {EmployeeManager.department_code(employee['employee_id'])} | "
                    f"Points: {employee['score']} | Tenure: {employee['tenure']} month(s)"
                )
                lines.append(colorize(row, color) if colored else row)
            lines.append("")
        return lines

    def display_results(self) -> None:
        """Print winners grouped by prize with per-prize terminal colors."""
        if not self.has_results():
            print("No draw results available.")
            return
        for line in self._result_lines(colored=True):
            print(line)

    # ----------------------------------------------------------- fairness
    def _unique_winners(self) -> list[dict]:
        seen: set[str] = set()
        unique = []
        for winners in self._results.values():
            for employee in winners:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    unique.append(employee)
        return unique

    @staticmethod
    def _verdict(p_value: float) -> str:
        if p_value > ALPHA:
            return "Statistically consistent with randomness"
        return "Not statistically consistent with randomness (p <= 0.05)"

    def _build_fairness(self, employees: list[dict]) -> tuple[list[str], bool]:
        if not employees:
            raise ValueError("The employee list is empty.")
        total = len(employees)
        population_scores = [e["score"] for e in employees]
        winners = self._unique_winners()

        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {total}",
            f"Unique winners: {len(winners)}",
            "",
        ]
        if not winners:
            lines.append("No winners to evaluate.")
            return lines, False

        # 1. Z-test on participation points
        winner_scores = [w["score"] for w in winners]
        z_result = z_test_mean(winner_scores, population_scores)
        lines += [
            "[1] Participation points - Z-test (winners vs overall)",
            f"  Mean points of winners: {mean(winner_scores):.2f}",
            f"  Overall mean points: {mean(population_scores):.2f}",
            f"  Z statistic: {z_result.statistic:.4f}",
            f"  p-value: {z_result.p_value:.4f}",
            f"  Result: {self._verdict(z_result.p_value)}",
            "",
        ]

        # 2. Chi-square test on department winner ratios
        headcount: dict[str, int] = {}
        for employee in employees:
            code = EmployeeManager.department_code(employee["employee_id"])
            headcount[code] = headcount.get(code, 0) + 1
        winner_counts: dict[str, int] = {}
        for employee in winners:
            code = EmployeeManager.department_code(employee["employee_id"])
            winner_counts[code] = winner_counts.get(code, 0) + 1

        codes = sorted(headcount)
        expected = [headcount[c] * len(winners) / total for c in codes]
        observed = [winner_counts.get(c, 0) for c in codes]
        chi_result = chi_square_test(observed, expected)

        lines.append("[2] Department winner ratio - Chi-square test")
        for code, expect, obs in zip(codes, expected, observed):
            lines.append(
                f"  Department {code}: headcount {headcount[code]} "
                f"({headcount[code] / total:.2%}), expected winners {expect:.2f}, "
                f"observed winners {obs}"
            )
        lines += [
            f"  Chi-square (χ²): {chi_result.statistic:.4f}",
            f"  Degrees of freedom: {chi_result.degrees_of_freedom}",
            f"  p-value: {chi_result.p_value:.4f}",
            f"  Result: {self._verdict(chi_result.p_value)}",
            "",
        ]

        consistent = z_result.passed(ALPHA) and chi_result.passed(ALPHA)
        overall = (
            "Statistically consistent with randomness"
            if consistent
            else "Not statistically consistent with randomness"
        )
        lines.append(f"Overall conclusion: {overall}")
        return lines, consistent

    def display_fairness_report(self, employees: list[dict]) -> None:
        """Print the fairness report in English."""
        if not self.has_results():
            print("No draw results available for a fairness report.")
            return
        lines, _ = self._build_fairness(employees)
        for line in lines:
            print(line)

    # -------------------------------------------------------------- export
    def generate_report_content(self, employees: list[dict]) -> str:
        """Full text content of the TXT result file."""
        lines = [
            "LOTTERY RESULTS",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines += self._result_lines(colored=False)
        fairness_lines, _ = self._build_fairness(employees)
        lines += fairness_lines
        return "\n".join(lines) + "\n"

    def save_report(self, employees: list[dict]) -> str:
        """Save the results and fairness report to a TXT file; returns its path."""
        if not self.has_results():
            raise ValueError("No draw results to save. Run a lottery first.")
        content = self.generate_report_content(employees)
        return self._file_utils.save_result_file(content, directory=".", when=datetime.now())
