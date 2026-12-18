"""Result presentation, fairness report and TXT export."""

import os
import statistics
from collections import Counter
from datetime import datetime

from modules.fairness import (
    SIGNIFICANCE_LEVEL,
    z_test_mean,
    chi_square_statistic,
    chi_square_sf,
)
from utils.console import colorize, RED, BLUE, GREEN
from utils.file_utils import FileUtils


PRIZE_COLORS = (RED, BLUE, GREEN)
SEPARATOR = "=" * 60
REPORT_TITLE = "Cheng Qingdao District 1 Lottery Results"


def _department_of(employee_id: str) -> str:
    return employee_id[:2]


def _verdict(p_value: float) -> str:
    if p_value > SIGNIFICANCE_LEVEL:
        return "Statistically consistent with randomness"
    return "Statistically inconsistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays draw results and fairness analysis, and exports them to TXT."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results) -> None:
        self._results = {name: list(group) for name, group in results.items()}

    def has_results(self) -> bool:
        return bool(self._results)

    # ----- results -------------------------------------------------------

    def show_results(self) -> None:
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("No draw results available.")
            return
        for index, (prize_name, group) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else None
            print(colorize(f"=== {prize_name} ({len(group)} winner(s)) ===", color))
            for line in self._group_lines(group):
                print(colorize(line, color))
            print()

    @staticmethod
    def _group_lines(group: list) -> list:
        if not group:
            return ["  No winners."]
        lines = [f"  {'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}"]
        for index, e in enumerate(group, start=1):
            lines.append(
                f"  {index:<5}{e['name']:<14}{e['employee_id']:<14}"
                f"{_department_of(e['employee_id']):<6}{e['score']:<8}{e['tenure']:<10}"
            )
        return lines

    def _results_plain_lines(self) -> list:
        if not self._results:
            return ["No draw results available."]
        lines = []
        for prize_name, group in self._results.items():
            lines.append(f"=== {prize_name} ({len(group)} winner(s)) ===")
            lines.extend(self._group_lines(group))
            lines.append("")
        return lines

    # ----- fairness ------------------------------------------------------

    def _all_winners(self) -> list:
        return [w for group in self._results.values() for w in group]

    def _fairness_lines(self, employees: list) -> list:
        lines = [SEPARATOR, "FAIRNESS REPORT", SEPARATOR]
        if not employees:
            lines.append("No employees available for fairness analysis.")
            return lines
        winners = self._all_winners()
        if not winners:
            lines.append("No winners to analyze.")
            return lines
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Total winner entries: {len(winners)}")
        lines.append("")
        lines.extend(self._z_test_lines(employees, winners))
        lines.append("")
        lines.extend(self._chi_square_lines(employees, winners))
        lines.append(SEPARATOR)
        return lines

    @staticmethod
    def _z_test_lines(employees: list, winners: list) -> list:
        scores = [e["score"] for e in employees]
        population_mean = sum(scores) / len(scores)
        population_sd = statistics.pstdev(scores) if len(scores) > 1 else 0.0
        winner_mean = sum(w["score"] for w in winners) / len(winners)
        lines = [
            "[Test 1] Participation points: Z-test of winners' mean vs overall mean",
            f"  Overall mean points: {population_mean:.4f}",
            f"  Winners' mean points: {winner_mean:.4f}",
            f"  Winner count: {len(winners)}",
        ]
        z, p = z_test_mean(winner_mean, population_mean, population_sd, len(winners))
        if z is None:
            lines.append("  Z-test not applicable (no variance in participation points).")
        else:
            lines.append(f"  Z = {z:.4f}, p-value = {p:.4f}")
            lines.append(f"  Result: {_verdict(p)}")
        return lines

    @staticmethod
    def _chi_square_lines(employees: list, winners: list) -> list:
        headcount = Counter(_department_of(e["employee_id"]) for e in employees)
        win_counts = Counter(_department_of(w["employee_id"]) for w in winners)
        total_emp = len(employees)
        total_win = len(winners)
        departments = sorted(headcount)
        observed = [win_counts.get(d, 0) for d in departments]
        expected = [total_win * headcount[d] / total_emp for d in departments]

        lines = [
            "[Test 2] Department winner ratio vs department headcount proportion (Chi-square)",
            f"  {'Dept':<8}{'Headcount':>10}{'Share%':>10}{'Winners':>10}{'WinShare%':>12}",
        ]
        for d, o in zip(departments, observed):
            lines.append(
                f"  {d:<8}{headcount[d]:>10}{headcount[d] / total_emp * 100:>10.2f}"
                f"{o:>10}{o / total_win * 100:>12.2f}"
            )
        if len(departments) < 2:
            lines.append("  Chi-square test not applicable (only one department).")
            return lines
        stat = chi_square_statistic(observed, expected)
        df = len(departments) - 1
        p = chi_square_sf(stat, df)
        lines.append(f"  χ² (chi2) = {stat:.4f}, df = {df}, p-value = {p:.4f}")
        if any(e < 5 for e in expected):
            lines.append("  Note: some expected counts are below 5; the approximation may be inaccurate.")
        lines.append(f"  Result: {_verdict(p)}")
        return lines

    def display_fairness_report(self, employees) -> None:
        for line in self._fairness_lines(list(employees)):
            print(line)

    # ----- export --------------------------------------------------------

    def generate_report_content(self, employees) -> str:
        employees = list(employees)
        lines = [
            SEPARATOR,
            REPORT_TITLE,
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            SEPARATOR,
            "",
            "DRAW RESULTS",
            "",
        ]
        lines.extend(self._results_plain_lines())
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees, directory=None) -> str:
        directory = directory or os.getcwd()
        filename = self._file_utils.build_timestamped_filename("LotteryResults")
        path = os.path.join(directory, filename)
        content = self.generate_report_content(employees)
        return self._file_utils.write_text(path, content)
