"""Result presentation, fairness verification and report generation."""
from __future__ import annotations

import datetime
import os
import sys

from modules.employee_manager import get_department
from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_test, mean, one_sample_t_test

RESET = "\033[0m"
PRIZE_COLORS = {
    0: "\033[31m",  # First Prize: red
    1: "\033[34m",  # Second Prize: blue
    2: "\033[32m",  # Third Prize: green
}
SIGNIFICANCE_LEVEL = 0.05
SEPARATOR = "=" * 70


class ResultDisplay:
    """Shows draw results, fairness report, and saves them to TXT files."""

    def __init__(self, file_utils: FileUtils | None = None) -> None:
        self._results: dict[str, list[dict]] = {}
        self._file_utils = file_utils or FileUtils()
        self._use_color = sys.stdout.isatty() and "NO_COLOR" not in os.environ

    def set_results(self, results: dict) -> None:
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    # ---------------------------------------------------------- result view
    def display_results(self) -> None:
        if not self._results:
            print("No draw results available. Please run a draw first.")
            return
        for line in self._result_lines(colored=self._use_color):
            print(line)

    def _result_lines(self, colored: bool = False) -> list[str]:
        lines: list[str] = []
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS.get(index, "") if colored else ""
            reset = RESET if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append("  (no winners: draw not executed or terminated)")
            else:
                lines.append(
                    f"  {'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<6}"
                    f"{'Points':<8}{'Tenure(m)':<10}"
                )
                for number, emp in enumerate(winners, start=1):
                    lines.append(
                        f"{color}  {number:<5}{emp['name']:<14}{emp['employee_id']:<14}"
                        f"{get_department(emp['employee_id']):<6}{emp['score']:<8}"
                        f"{emp['tenure']:<10}{reset}"
                    )
            lines.append("")
        return lines

    # ------------------------------------------------------------ fairness
    def _unique_winners(self) -> list[dict]:
        seen: set[str] = set()
        unique: list[dict] = []
        for winners in self._results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _fairness_lines(self, employees: list[dict]) -> list[str]:
        lines = ["=== Fairness Report ===", f"Population size: {len(employees)}"]
        if not employees:
            lines.append("No employee data available.")
            lines.append("Verdict: INCONCLUSIVE")
            return lines

        winners = self._unique_winners()
        n = len(winners)
        lines.append(f"Unique winners: {n}")
        if n < 2:
            lines.append("Insufficient winners (at least 2 required) for statistical testing.")
            lines.append("Verdict: INCONCLUSIVE")
            return lines

        # Test 1: winners' participation points vs overall mean (one-sample t-test)
        population_mean = mean([emp["score"] for emp in employees])
        winner_scores = [emp["score"] for emp in winners]
        t_stat, p_score = one_sample_t_test(winner_scores, population_mean)
        lines.append("")
        lines.append("[1] Participation points: winners vs overall mean (one-sample t-test)")
        lines.append(f"  Overall mean points: {population_mean:.2f}")
        lines.append(f"  Winners mean points: {mean(winner_scores):.2f}")
        lines.append(f"  t = {t_stat:.4f}, df = {n - 1}, two-sided p-value = {p_score:.4f}")

        # Test 2: department winner ratio vs department proportion (chi-square)
        total_pop = len(employees)
        dept_totals: dict[str, int] = {}
        for emp in employees:
            dept = get_department(emp["employee_id"])
            dept_totals[dept] = dept_totals.get(dept, 0) + 1
        dept_wins: dict[str, int] = {}
        for emp in winners:
            dept = get_department(emp["employee_id"])
            dept_wins[dept] = dept_wins.get(dept, 0) + 1

        depts = sorted(dept_totals)
        observed = [dept_wins.get(dept, 0) for dept in depts]
        expected = [n * dept_totals[dept] / total_pop for dept in depts]
        chi2, df, p_dept = chi_square_test(observed, expected)

        lines.append("")
        lines.append("[2] Department winner ratio vs department proportion (chi-square goodness-of-fit)")
        lines.append(f"  {'Dept':<6}{'Headcount':<11}{'Share':<10}{'Winners':<9}{'Win ratio':<10}")
        for dept, obs in zip(depts, observed):
            share = dept_totals[dept] / total_pop
            ratio = obs / n
            lines.append(
                f"  {dept:<6}{dept_totals[dept]:<11}{share * 100:<10.2f}"
                f"{obs:<9}{ratio * 100:<10.2f}"
            )
        lines.append(f"  chi2 = {chi2:.4f}, df = {df}, p-value = {p_dept:.4f}")
        small_cells = sum(1 for e in expected if e < 5)
        if small_cells:
            lines.append(
                f"  Note: {small_cells} department(s) have expected count < 5; "
                "the chi-square approximation is rough."
            )

        lines.append("")
        reasonable = p_score >= SIGNIFICANCE_LEVEL and p_dept >= SIGNIFICANCE_LEVEL
        if reasonable:
            lines.append("Verdict: REASONABLE - no statistically significant deviation detected (alpha = 0.05).")
        else:
            lines.append("Verdict: ATTENTION - statistically significant deviation detected; review the draw.")
        return lines

    def display_fairness_report(self, employees: list[dict]) -> None:
        for line in self._fairness_lines(employees):
            print(line)

    # -------------------------------------------------------------- report
    def generate_report_content(self, employees: list[dict]) -> str:
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {now}",
            SEPARATOR,
            "",
            "=== Draw Results ===",
            "",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append(SEPARATOR)
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: list[dict]) -> str:
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped_text("lottery_report", content)
