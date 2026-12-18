"""Result presentation: colored winner lists, fairness report and TXT export."""

import math
import statistics
from collections import Counter
from datetime import datetime

from modules.employee_manager import get_department
from utils.file_utils import FileUtils
from utils.formatter import format_table


RESET_CODE = "\033[0m"
RESULT_HEADERS = ["#", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]
SIGNIFICANCE_LEVEL = 0.05


def _color_for_prize(prize_name: str):
    """ANSI color code: First=red, Second=blue, Third=green, others=default (None)."""
    key = str(prize_name).strip().lower()
    if key in ("first prize", "一等奖"):
        return "31"
    if key in ("second prize", "二等奖"):
        return "34"
    if key in ("third prize", "三等奖"):
        return "32"
    return None


def _colorize(text: str, code) -> str:
    if not code:
        return text
    return f"\033[{code}m{text}{RESET_CODE}"


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT files."""

    def __init__(self) -> None:
        self.results = {}
        self._file_utils = FileUtils()

    def set_results(self, results) -> None:
        self.results = dict(results or {})

    # ------------------------------------------------------------ results view
    def _result_lines(self, colored: bool = False) -> list:
        lines = []
        if not self.results:
            return ["No draw results available."]
        for prize_name, winners in self.results.items():
            code = _color_for_prize(prize_name) if colored else None
            header = f"=== {prize_name} ({len(winners)} winner(s)) ==="
            lines.append(_colorize(header, code))
            if not winners:
                lines.append(_colorize("  No winners (draw terminated or no eligible candidates).", code))
            else:
                rows = [
                    [i, e["name"], e["employee_id"], get_department(e["employee_id"]), e["score"], e["tenure"]]
                    for i, e in enumerate(winners, start=1)
                ]
                for line in format_table(RESULT_HEADERS, rows).splitlines():
                    lines.append(_colorize(line, code))
            lines.append("")
        return lines

    def display_results(self) -> None:
        for line in self._result_lines(colored=True):
            print(line)

    # --------------------------------------------------------------- fairness
    def _unique_winners(self) -> list:
        seen = set()
        unique = []
        for winners in self.results.values():
            for employee in winners:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    unique.append(employee)
        return unique

    def _fairness_lines(self, employees) -> list:
        emps = list(employees or [])
        lines = ["=== Fairness Report ==="]
        if not emps:
            lines.append("No employee data available.")
            return lines
        winners = self._unique_winners()
        if not winners:
            lines.append("No winners recorded; fairness analysis is not available.")
            return lines

        pop_scores = [e["score"] for e in emps]
        pop_mean = statistics.fmean(pop_scores)
        pool_std = statistics.stdev(pop_scores) if len(pop_scores) > 1 else 0.0
        win_scores = [e["score"] for e in winners]
        win_mean = statistics.fmean(win_scores)
        n = len(win_scores)

        if pool_std == 0:
            z_stat = 0.0
            p_value = 1.0
            lines.append("Note: all participation points are identical; Z-test is degenerate.")
        else:
            z_stat = (win_mean - pop_mean) / (pool_std / math.sqrt(n))
            p_value = math.erfc(abs(z_stat) / math.sqrt(2))

        lines.append("-- Participation points: winners vs. overall (Z-test) --")
        lines.append(f"Total employees: {len(emps)}")
        lines.append(f"Unique winners: {n}")
        lines.append(f"Overall mean points: {pop_mean:.2f}")
        lines.append(f"Winners mean points: {win_mean:.2f}")
        lines.append(f"Standard deviation (sample): {pool_std:.2f}")
        lines.append(f"Z statistic: {z_stat:.4f}")
        lines.append(f"Z-test p-value (two-tailed): {p_value:.4f}")
        if p_value < SIGNIFICANCE_LEVEL:
            lines.append(
                f"Conclusion: winners' mean points differ significantly from the overall mean (p-value < {SIGNIFICANCE_LEVEL})."
            )
        else:
            lines.append(
                f"Conclusion: no significant difference at the {SIGNIFICANCE_LEVEL} level (p-value >= {SIGNIFICANCE_LEVEL})."
            )

        lines.append("")
        lines.append("-- Department-wise winner ratios vs. department proportions --")
        pop_counts = Counter(get_department(e["employee_id"]) for e in emps)
        win_counts = Counter(get_department(e["employee_id"]) for e in winners)
        rows = []
        for dept in sorted(pop_counts):
            pop_share = pop_counts[dept] / len(emps) * 100
            win_share = win_counts.get(dept, 0) / n * 100
            rows.append(
                [
                    dept,
                    pop_counts[dept],
                    f"{pop_share:.2f}%",
                    win_counts.get(dept, 0),
                    f"{win_share:.2f}%",
                    f"{win_share - pop_share:+.2f}",
                ]
            )
        lines.extend(
            format_table(
                ["Department", "Headcount", "Proportion", "Winners", "Winner ratio", "Difference (pp)"],
                rows,
            ).splitlines()
        )
        return lines

    def display_fairness_report(self, employees) -> None:
        for line in self._fairness_lines(employees):
            print(line)

    # ----------------------------------------------------------- file export
    def generate_report_content(self, employees) -> str:
        lines = [
            "Cheng Qingdao District 1 Lottery System - Draw Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=== Draw Results ===",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        content = self.generate_report_content(employees)
        return self._file_utils.save_text(content, "lottery_report")
