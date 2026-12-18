"""Result presentation, fairness analysis, and report generation."""

import datetime
import math
import statistics
from collections import Counter
from typing import Dict, List

from utils.file_utils import FileUtils


PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]  # red, blue, green
COLOR_RESET = "\033[0m"


class ResultDisplay:
    """Displays draw results and generates fairness reports."""

    ALPHA = 0.05

    def __init__(self) -> None:
        self._results: Dict[str, List[dict]] = {}
        self._file_utils = FileUtils()

    def set_results(self, results: Dict[str, List[dict]]) -> None:
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self) -> bool:
        return bool(self._results)

    def _all_winners(self) -> List[dict]:
        winners: List[dict] = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    @staticmethod
    def _department(employee_id: str) -> str:
        return employee_id[:2]

    def _winner_rows(self, winners: List[dict], color: str = "") -> List[str]:
        header = (
            f"{'No.':<5}{'Name':<16}{'Employee ID':<14}"
            f"{'Dept':<7}{'Points':>8}{'Tenure(m)':>11}"
        )
        lines = [header, "-" * len(header)]
        for index, emp in enumerate(winners, start=1):
            row = (
                f"{index:<5}{emp['name']:<16}{emp['employee_id']:<14}"
                f"{self._department(emp['employee_id']):<7}"
                f"{emp['score']:>8}{emp['tenure']:>11}"
            )
            lines.append(f"{color}{row}{COLOR_RESET if color else ''}")
        return lines

    def display_results(self) -> None:
        """Print winners grouped by prize with colors per prize tier."""
        if not self._results:
            print("No draw results available.")
            return
        for index, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else ""
            title = f"=== {name} ==="
            print(f"{color}{title}{COLOR_RESET if color else ''}")
            if not winners:
                print("  No winners (draw terminated or no candidates).")
            else:
                for line in self._winner_rows(winners, color):
                    print(line)
            print()

    def _results_section(self) -> List[str]:
        lines = ["DRAW RESULTS", "=" * 60]
        if not self._results:
            lines.append("No draw results available.")
        for name, winners in self._results.items():
            lines.append(f"\n[{name}]")
            if not winners:
                lines.append("No winners.")
            else:
                lines.extend(self._winner_rows(winners))
        lines.append("")
        return lines

    def _fairness_lines(self, employees: List[dict]) -> List[str]:
        lines = ["FAIRNESS REPORT", "=" * 60]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._all_winners()
        if not winners:
            lines.append("No winners recorded; fairness analysis cannot be performed.")
            return lines

        # 1. Z-test on participation points
        population_scores = [float(e["score"]) for e in employees]
        pop_mean = statistics.fmean(population_scores)
        pop_sd = statistics.pstdev(population_scores)
        winner_scores = [float(w["score"]) for w in winners]
        winner_mean = statistics.fmean(winner_scores)
        n = len(winner_scores)

        lines.append("1. Participation points: winners vs overall (Z-test)")
        lines.append(f"   Overall mean points : {pop_mean:.4f}")
        lines.append(f"   Winners mean points : {winner_mean:.4f}")
        lines.append(f"   Population std dev  : {pop_sd:.4f}")
        lines.append(f"   Number of winners   : {n}")
        if pop_sd == 0:
            z_value = 0.0
            p_value = 1.0
            lines.append("   Note: all employees have identical points; Z-test is degenerate.")
        else:
            z_value = (winner_mean - pop_mean) / (pop_sd / math.sqrt(n))
            p_value = math.erfc(abs(z_value) / math.sqrt(2.0))
        lines.append(f"   Z statistic         : {z_value:.4f}")
        lines.append(f"   p-value (two-sided) : {p_value:.4f}")
        if p_value < self.ALPHA:
            lines.append(
                f"   Conclusion: difference is statistically significant (alpha = {self.ALPHA})."
            )
        else:
            lines.append(
                f"   Conclusion: no statistically significant difference (alpha = {self.ALPHA})."
            )
        lines.append("")

        # 2. Department-wise comparison
        headcount = Counter(self._department(e["employee_id"]) for e in employees)
        win_counts = Counter(self._department(w["employee_id"]) for w in winners)
        total_people = len(employees)
        total_winners = len(winners)
        lines.append("2. Department-wise winner ratios vs department proportions")
        lines.append(
            f"   {'Dept':<8}{'Headcount':>10}{'Headcount%':>12}"
            f"{'Winners':>9}{'Winner%':>10}{'WinRate%':>10}"
        )
        for dept in sorted(set(headcount) | set(win_counts)):
            hc = headcount.get(dept, 0)
            wc = win_counts.get(dept, 0)
            hc_pct = hc / total_people * 100 if total_people else 0.0
            win_pct = wc / total_winners * 100 if total_winners else 0.0
            rate = wc / hc * 100 if hc else 0.0
            lines.append(
                f"   {dept:<8}{hc:>10}{hc_pct:>11.2f}%{wc:>9}{win_pct:>9.2f}%{rate:>9.2f}%"
            )
        lines.append("")
        return lines

    def display_fairness_report(self, employees: List[dict]) -> None:
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees: List[dict]) -> str:
        """Build the full TXT report content (results and fairness report)."""
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {timestamp}",
            "",
        ]
        lines.extend(self._results_section())
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: List[dict]) -> str:
        """Save the report as a TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.make_output_path("lottery_report")
        return self._file_utils.write_text(path, content)
