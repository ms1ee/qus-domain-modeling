"""Result presentation, fairness verification and report generation."""

import math
import sys
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.formatting import colorize, format_table

# Terminal colors by prize rank: First (red), Second (blue), Third (green).
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]


def _mean(values):
    return sum(values) / len(values) if values else 0.0


def _population_std(values):
    n = len(values)
    if n == 0:
        return 0.0
    mu = _mean(values)
    return math.sqrt(sum((v - mu) ** 2 for v in values) / n)


def _department(employee):
    """Department code = first two characters of the employee ID (as text)."""
    return str(employee["employee_id"])[:2]


def _num(value):
    """Convert a numeric-looking value to float for statistics."""
    return float(value)


class ResultDisplay:
    """Displays lottery results and produces fairness reports."""

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()
        self.use_color = sys.stdout.isatty()

    def set_results(self, results):
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        self.results = dict(results) if results else {}

    # ----------------------------------------------------------- draw results
    def _results_text(self, colored):
        if not self.results:
            return "暂无抽奖结果。"
        blocks = []
        for index, (prize, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else None
            title = f"=== {prize}（{len(winners)} 人）==="
            blocks.append(colorize(title, color, colored))
            if not winners:
                blocks.append("  （无中奖人员）")
            else:
                rows = [
                    [i, w["name"], w["employee_id"], _department(w),
                     w["score"], w["tenure"]]
                    for i, w in enumerate(winners, start=1)
                ]
                table = format_table(
                    ["序号", "姓名", "员工编号", "部门", "积分", "工龄(月)"], rows
                )
                blocks.append(colorize(table, color, colored))
            blocks.append("")
        return "\n".join(blocks)

    def display_results(self):
        """Print draw results grouped by prize, colored by prize rank."""
        print(self._results_text(self.use_color))

    # ---------------------------------------------------------- fairness
    def _unique_winners(self):
        seen = set()
        winners = []
        for prize_winners in self.results.values():
            for winner in prize_winners:
                key = str(winner["employee_id"])
                if key not in seen:
                    seen.add(key)
                    winners.append(winner)
        return winners

    def _fairness_text(self, employees):
        lines = ["=" * 64, "FAIRNESS REPORT", "=" * 64]
        n = len(employees)
        if n == 0:
            lines.append("No employee data available.")
            return "\n".join(lines)

        winners = self._unique_winners()
        m = len(winners)
        lines.append(f"Total employees: {n}")
        lines.append(f"Total unique winners: {m}")
        if m == 0:
            lines.append("No winners to evaluate.")
            return "\n".join(lines)

        scores = [_num(e["score"]) for e in employees]
        overall_mean = _mean(scores)
        overall_std = _population_std(scores)
        winner_mean = _mean([_num(w["score"]) for w in winners])

        lines.append("")
        lines.append("1. Participation points: Z-test of winners vs. overall mean")
        lines.append(f"   Overall mean points:   {overall_mean:.4f}")
        lines.append(f"   Winners mean points:   {winner_mean:.4f}")
        lines.append(f"   Overall std (population): {overall_std:.4f}")

        if overall_std > 0:
            z = (winner_mean - overall_mean) / (overall_std / math.sqrt(m))
            p_value = math.erfc(abs(z) / math.sqrt(2))  # two-sided
        else:
            z = 0.0
            p_value = 1.0
            lines.append("   Note: standard deviation is zero; Z-test not meaningful (z set to 0).")

        lines.append(f"   Z statistic:           {z:.4f}")
        lines.append(f"   Two-sided p-value:     {p_value:.4f}")
        if p_value < 0.05:
            conclusion = "winners' mean points differ significantly from the overall mean (p < 0.05)."
        else:
            conclusion = "no significant difference from the overall mean detected (p >= 0.05)."
        lines.append(f"   Conclusion: {conclusion}")

        emp_counts = Counter(_department(e) for e in employees)
        win_counts = Counter(_department(w) for w in winners)
        rows = []
        for dept in sorted(emp_counts):
            emp_share = emp_counts[dept] / n
            win_share = win_counts.get(dept, 0) / m
            rows.append([
                dept,
                emp_counts[dept],
                f"{emp_share * 100:.2f}%",
                win_counts.get(dept, 0),
                f"{win_share * 100:.2f}%",
                f"{(win_share - emp_share) * 100:+.2f}%",
            ])
        lines.append("")
        lines.append("2. Department winner ratio vs. department proportion")
        lines.append(format_table(
            ["Dept", "Employees", "Emp Share", "Winners", "Win Share", "Difference"],
            rows,
        ))
        return "\n".join(lines)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print(self._fairness_text(employees))

    # ------------------------------------------------------------- output
    def generate_report_content(self, employees):
        """Return the full text of the TXT report (draw results + fairness)."""
        parts = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=" * 64,
            "DRAW RESULTS",
            "=" * 64,
            self._results_text(colored=False),
            "",
            self._fairness_text(employees),
            "",
        ]
        return "\n".join(parts)

    def save_report(self, employees):
        """Save the report as a TXT file and return its absolute path."""
        content = self.generate_report_content(employees)
        path = self.file_utils.make_timestamped_path("lottery_report", ".txt")
        return self.file_utils.write_text(path, content)
