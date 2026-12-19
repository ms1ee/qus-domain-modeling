"""Result presentation, fairness analysis and TXT report export."""

import math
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
    winner_count: int
    winner_ratio: float


@dataclass
class FairnessReport:
    winner_count: int
    winner_mean_points: float
    overall_mean_points: float
    z_score: float
    p_value: float
    department_rows: list
    generated_at: datetime


class ResultDisplay:
    """Displays draw results and produces fairness reports.

    results: {prize name: [employee dicts]} in draw order. Colours follow the
    draw order: first prize red, second blue, third green, others default.
    """

    COLOR_CODES = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}
    RESET = "\033[0m"
    REPORT_DIR = "lottery_results"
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
        p_value = math.erfc(abs(z_score) / math.sqrt(2))

        total = len(employees)
        headcounts = Counter(self.department_code(e["employee_id"]) for e in employees)
        winner_counts = Counter(self.department_code(w["employee_id"]) for w in winners)
        rows = []
        for code in sorted(headcounts):
            headcount = headcounts[code]
            winner_count = winner_counts.get(code, 0)
            rows.append(
                DepartmentRow(
                    code=code,
                    headcount=headcount,
                    headcount_ratio=headcount / total,
                    winner_count=winner_count,
                    winner_ratio=winner_count / n,
                )
            )

        return FairnessReport(
            winner_count=n,
            winner_mean_points=winner_mean,
            overall_mean_points=overall_mean,
            z_score=z_score,
            p_value=p_value,
            department_rows=rows,
            generated_at=datetime.now(),
        )

    def _fairness_lines(self, report: FairnessReport) -> list:
        lines = [
            f"Winners evaluated (unique): {report.winner_count}",
            f"Mean participation points - winners: {report.winner_mean_points:.4f}",
            f"Mean participation points - overall: {report.overall_mean_points:.4f}",
            f"Z-score: {report.z_score:.4f}",
            f"P-value (two-tailed): {report.p_value:.6f}",
        ]
        if report.p_value < self.SIGNIFICANCE_LEVEL:
            lines.append(
                "Interpretation: the difference is statistically significant at the 0.05 level."
            )
        else:
            lines.append(
                "Interpretation: no statistically significant difference at the 0.05 level."
            )
        lines.append("")
        lines.append("Department analysis (department = first 2 digits of employee ID):")
        lines.append(
            f"{'Dept':<8}{'Headcount':>10}{'Headcount %':>14}{'Winners':>10}{'Winner %':>12}"
        )
        for row in report.department_rows:
            lines.append(
                f"{row.code:<8}{row.headcount:>10}{row.headcount_ratio * 100:>13.2f}%"
                f"{row.winner_count:>10}{row.winner_ratio * 100:>11.2f}%"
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

    def save_report(self, employees) -> str:
        content = self.generate_report_content(employees)
        path = self._file_utils.timestamped_path(self.REPORT_DIR, "lottery_report", "txt")
        return self._file_utils.write_text(path, content)
