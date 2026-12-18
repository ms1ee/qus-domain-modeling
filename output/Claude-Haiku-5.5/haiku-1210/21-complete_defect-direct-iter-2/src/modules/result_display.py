"""Result presentation, fairness analysis and report generation."""

import math
from collections import OrderedDict
from datetime import datetime

from modules.employee_manager import get_department, format_employee_row, HEADER_LINE
from utils.colors import colorize, RED, BLUE, GREEN
from utils.file_utils import FileUtils

PRIZE_COLORS = (RED, BLUE, GREEN)  # First, Second, Third; others use default color
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and fairness reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    # ------------------------------------------------------------------ #
    # Draw results
    # ------------------------------------------------------------------ #
    def display_results(self):
        if not self._results:
            print("No draw results available.")
            return
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else None
            print()
            print(colorize(f"[{prize_name}] - {len(winners)} winner(s)", color))
            if not winners:
                print("  (no winners)")
                continue
            print(colorize(HEADER_LINE, color))
            for position, winner in enumerate(winners, start=1):
                print(colorize(format_employee_row(position, winner), color))

    # ------------------------------------------------------------------ #
    # Fairness report
    # ------------------------------------------------------------------ #
    def display_fairness_report(self, employees):
        print(self._build_fairness_section(employees))

    def _unique_winners(self):
        unique = OrderedDict()
        for winners in self._results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    def _calculate_fairness(self, employees):
        winners = self._unique_winners()
        if not employees or not winners:
            return None

        scores = [float(e["score"]) for e in employees]
        n_total = len(scores)
        pop_mean = sum(scores) / n_total
        pop_std = math.sqrt(sum((x - pop_mean) ** 2 for x in scores) / n_total)

        win_scores = [float(w["score"]) for w in winners]
        win_mean = sum(win_scores) / len(win_scores)

        z_stat = None
        p_value = None
        if pop_std > 0 and n_total > 1:
            standard_error = pop_std / math.sqrt(len(win_scores))
            z_stat = (win_mean - pop_mean) / standard_error
            p_value = math.erfc(abs(z_stat) / math.sqrt(2))  # two-sided normal p-value

        headcount = {}
        for employee in employees:
            dept = get_department(employee["employee_id"])
            headcount[dept] = headcount.get(dept, 0) + 1
        win_count = {}
        for winner in winners:
            dept = get_department(winner["employee_id"])
            win_count[dept] = win_count.get(dept, 0) + 1

        departments = []
        for dept in sorted(headcount):
            hc = headcount[dept]
            wc = win_count.get(dept, 0)
            departments.append({
                "dept": dept,
                "headcount": hc,
                "dept_share": hc / n_total,
                "winners": wc,
                "winner_share": wc / len(winners),
                "win_rate": wc / hc,
            })

        return {
            "total": n_total,
            "winner_count": len(winners),
            "pop_mean": pop_mean,
            "pop_std": pop_std,
            "win_mean": win_mean,
            "z": z_stat,
            "p_value": p_value,
            "departments": departments,
        }

    def _build_fairness_section(self, employees):
        fairness = self._calculate_fairness(employees)
        lines = ["=== Fairness Report ==="]
        if fairness is None:
            lines.append("No winners or no employee data; fairness report unavailable.")
            return "\n".join(lines)

        lines.append(f"Total employees: {fairness['total']}")
        lines.append(f"Total unique winners: {fairness['winner_count']}")
        lines.append("")
        lines.append("Participation points Z-test (prize winners vs overall):")
        lines.append(f"  Overall mean points: {fairness['pop_mean']:.4f}")
        lines.append(f"  Winners mean points: {fairness['win_mean']:.4f}")
        lines.append(f"  Population std deviation: {fairness['pop_std']:.4f}")
        if fairness["z"] is None:
            lines.append("  Z statistic: N/A (insufficient variation in points)")
            lines.append("  Two-sided p-value: N/A")
            lines.append("  Conclusion: cannot be evaluated")
        else:
            lines.append(f"  Z statistic: {fairness['z']:.4f}")
            lines.append(f"  Two-sided p-value: {fairness['p_value']:.4f}")
            if fairness["p_value"] < SIGNIFICANCE_LEVEL:
                conclusion = "winners' mean points differ significantly from the overall mean (p < 0.05)"
            else:
                conclusion = "no significant difference from the overall mean (p >= 0.05)"
            lines.append(f"  Conclusion: {conclusion}")
        lines.append("")
        lines.append("Department-wise winner ratios vs department proportions:")
        lines.append(
            f"  {'Dept':<6}{'Headcount':>10}{'Dept share':>12}{'Winners':>9}"
            f"{'Winner share':>14}{'Win rate':>10}"
        )
        for row in fairness["departments"]:
            lines.append(
                f"  {row['dept']:<6}{row['headcount']:>10}{row['dept_share'] * 100:>11.2f}%"
                f"{row['winners']:>9}{row['winner_share'] * 100:>13.2f}%"
                f"{row['win_rate'] * 100:>9.2f}%"
            )
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Report file
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {len(employees)}",
            "",
            "=== Draw Results ===",
        ]
        if not self._results:
            lines.append("No draw results.")
        for prize_name, winners in self._results.items():
            lines.append(f"[{prize_name}] - {len(winners)} winner(s)")
            if not winners:
                lines.append("  (no winners)")
            else:
                lines.append("  " + HEADER_LINE.strip())
                for position, winner in enumerate(winners, start=1):
                    lines.append("  " + format_employee_row(position, winner).strip())
            lines.append("")
        lines.append(self._build_fairness_section(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        return self._file_utils.save_text(content, prefix="lottery_report")
