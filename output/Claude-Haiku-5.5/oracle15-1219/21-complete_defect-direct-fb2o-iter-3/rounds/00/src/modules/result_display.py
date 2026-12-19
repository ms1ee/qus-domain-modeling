"""Draw result presentation, fairness analysis (Z-test, department ratios) and report export."""

import math
import statistics
from datetime import datetime

from utils.file_utils import FileUtils
from utils.helpers import get_department


class ResultDisplay:
    ANSI_RESET = "\033[0m"
    # First Prize: red, Second Prize: blue, Third Prize: green; others use default color.
    PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")
    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self):
        self.results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    # ---------------------------------------------------------- result viewing
    def display_results(self, use_color=True):
        print(self._render_results(use_color))

    def _render_results(self, use_color):
        if not self.results:
            return "No draw results available."
        header = f"{'No.':<5}{'Name':<12}{'Employee ID':<14}{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}"
        lines = ["=== Draw Results ==="]
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = self.PRIZE_COLORS[index] if use_color and index < len(self.PRIZE_COLORS) else ""
            reset = self.ANSI_RESET if color else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  (no winners: draw terminated or insufficient candidates){reset}")
            else:
                lines.append(f"{color}{header}{reset}")
                for i, emp in enumerate(winners, start=1):
                    row = (
                        f"{i:<5}{emp['name']:<12}{emp['employee_id']:<14}"
                        f"{get_department(emp['employee_id']):<6}{emp['score']:<8}{emp['tenure']:<10}"
                    )
                    lines.append(f"{color}{row}{reset}")
            lines.append("")
        return "\n".join(lines)

    # ------------------------------------------------------------- fairness
    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _fairness_section(self, employees):
        lines = ["=== Fairness Report ==="]
        total = len(employees)
        if total == 0:
            lines.append("No employee data available.")
            return "\n".join(lines)

        winners = self._unique_winners()
        n = len(winners)
        lines.append(f"Total employees: {total}")
        lines.append(f"Unique winners: {n}")
        if n == 0:
            lines.append("No winners to evaluate.")
            return "\n".join(lines)

        # 1) Z-test on participation points (winners' mean vs overall mean, known population std)
        all_scores = [emp["score"] for emp in employees]
        pop_mean = sum(all_scores) / total
        pop_std = statistics.pstdev(all_scores)
        win_mean = sum(w["score"] for w in winners) / n

        lines.append("")
        lines.append("[1] Participation points: winners vs overall (Z-test)")
        lines.append(f"  Overall mean points: {pop_mean:.4f}")
        lines.append(f"  Winners mean points: {win_mean:.4f}")
        lines.append(f"  Overall std deviation (population): {pop_std:.4f}")
        if pop_std == 0:
            lines.append("  Z statistic: N/A (zero variance in participation points)")
            p_value = 1.0 if win_mean == pop_mean else 0.0
        else:
            z_stat = (win_mean - pop_mean) / (pop_std / math.sqrt(n))
            p_value = math.erfc(abs(z_stat) / math.sqrt(2))  # two-sided
            lines.append(f"  Z statistic: {z_stat:.4f}")
        lines.append(f"  p-value (two-sided): {p_value:.4f}")
        if p_value < self.SIGNIFICANCE_LEVEL:
            lines.append("  Conclusion: significant difference at alpha=0.05 (draw may be biased)")
        else:
            lines.append("  Conclusion: no significant difference at alpha=0.05")

        # 2) Department winner ratios vs department proportions
        dept_pop = {}
        for emp in employees:
            dept = get_department(emp["employee_id"])
            dept_pop[dept] = dept_pop.get(dept, 0) + 1
        dept_win = {}
        for emp in winners:
            dept = get_department(emp["employee_id"])
            dept_win[dept] = dept_win.get(dept, 0) + 1

        lines.append("")
        lines.append("[2] Department winner ratio vs department proportion")
        lines.append(
            f"  {'Dept':<6}{'Headcount':>10}{'Share':>10}{'Winners':>10}{'Win share':>12}{'Diff':>10}"
        )
        for dept in sorted(dept_pop):
            count = dept_pop[dept]
            share = count / total
            win_count = dept_win.get(dept, 0)
            win_share = win_count / n
            diff = win_share - share
            lines.append(
                f"  {dept:<6}{count:>10}{share * 100:>9.2f}%{win_count:>10}"
                f"{win_share * 100:>11.2f}%{diff * 100:>+9.2f}%"
            )
        return "\n".join(lines)

    def display_fairness_report(self, employees):
        print(self._fairness_section(employees))

    # ------------------------------------------------------------ export
    def generate_report_content(self, employees):
        header = [
            "==========================================",
            " Cheng Qingdao District 1 Lottery Report",
            f" Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "==========================================",
            "",
        ]
        body = [
            self._render_results(use_color=False),
            self._fairness_section(employees),
        ]
        return "\n".join(header) + "\n" + "\n".join(body) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path("lottery_report")
        return self._file_utils.write_text(path, content)
