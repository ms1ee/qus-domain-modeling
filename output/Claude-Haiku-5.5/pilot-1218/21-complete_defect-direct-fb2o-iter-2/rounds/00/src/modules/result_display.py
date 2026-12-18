"""Result presentation, fairness verification and report generation."""

import math
from datetime import datetime
from statistics import mean, pstdev

from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    ANSI_RESET = "\033[0m"
    PRIZE_COLORS = {
        0: "\033[31m",  # First Prize: red
        1: "\033[34m",  # Second Prize: blue
        2: "\033[32m",  # Third Prize: green
    }
    ALPHA = 0.05

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()

    def set_results(self, results):
        self.results = dict(results) if results else {}

    # ------------------------------------------------------------------
    # Results view
    # ------------------------------------------------------------------
    def display_results(self):
        """Print winners grouped by prize with colors per prize rank."""
        if not self.results:
            print("暂无抽奖结果。")
            return
        print("\n===== 抽奖结果 =====")
        for rank, (name, winners) in enumerate(self.results.items()):
            color = self.PRIZE_COLORS.get(rank, "")
            reset = self.ANSI_RESET if color else ""
            print(f"{color}[{name}] 共 {len(winners)} 人{reset}")
            if not winners:
                print(f"{color}  （无中奖者）{reset}")
                continue
            print(f"{color}  {'序号':<6}{'姓名':<12}{'工号':<12}{'部门':<6}{'积分':<8}{'工龄(月)':<10}{reset}")
            for idx, emp in enumerate(winners, start=1):
                print(
                    f"{color}  {idx:<6}{emp['name']:<12}{emp['employee_id']:<12}"
                    f"{emp['employee_id'][:2]:<6}{emp['score']:<8}{emp['tenure']:<10}{reset}"
                )

    # ------------------------------------------------------------------
    # Fairness
    # ------------------------------------------------------------------
    def _unique_winners(self):
        seen = {}
        for winners in self.results.values():
            for emp in winners:
                seen.setdefault(emp["employee_id"], emp)
        return list(seen.values())

    def _compute_fairness(self, employees):
        winners = self._unique_winners()
        population = [emp["score"] for emp in employees]
        pop_mean = mean(population) if population else 0.0
        pop_std = pstdev(population) if len(population) > 1 else 0.0
        n = len(winners)

        stats = {
            "population_mean": pop_mean,
            "population_std": pop_std,
            "winner_count": n,
            "winner_mean": None,
            "z": None,
            "p": None,
            "note": "",
        }

        if n == 0:
            stats["note"] = "No winners; Z-test is not applicable."
        else:
            winner_mean = mean([emp["score"] for emp in winners])
            stats["winner_mean"] = winner_mean
            if pop_std == 0:
                stats["note"] = "Z-test is not applicable: zero variance in participation points."
            else:
                z = (winner_mean - pop_mean) / (pop_std / math.sqrt(n))
                stats["z"] = z
                stats["p"] = math.erfc(abs(z) / math.sqrt(2))  # two-sided p-value
        return stats

    def _department_rows(self, employees):
        total = len(employees)
        winners = self._unique_winners()
        n = len(winners)

        headcount = {}
        for emp in employees:
            dept = emp["employee_id"][:2]
            headcount[dept] = headcount.get(dept, 0) + 1
        win_count = {}
        for emp in winners:
            dept = emp["employee_id"][:2]
            win_count[dept] = win_count.get(dept, 0) + 1

        rows = []
        for dept in sorted(headcount):
            pop_ratio = headcount[dept] / total if total else 0.0
            wc = win_count.get(dept, 0)
            win_ratio = wc / n if n else 0.0
            rows.append((dept, headcount[dept], pop_ratio, wc, win_ratio, win_ratio - pop_ratio))
        return rows

    def _fairness_section(self, employees):
        lines = []
        stats = self._compute_fairness(employees)
        lines.append("===== Fairness Report =====")
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Overall mean participation points: {stats['population_mean']:.4f}")
        lines.append(f"Overall std. deviation (population): {stats['population_std']:.4f}")
        lines.append(f"Unique winners: {stats['winner_count']}")
        lines.append("")
        lines.append("Z-test: mean participation points of winners vs. overall mean")
        if stats["winner_mean"] is None:
            lines.append(f"  {stats['note']}")
        else:
            lines.append(f"  Winner mean: {stats['winner_mean']:.4f}")
            if stats["z"] is None:
                lines.append(f"  {stats['note']}")
            else:
                lines.append(f"  Z = {stats['z']:.4f}")
                lines.append(f"  p-value (two-sided) = {stats['p']:.4f}")
                if stats["p"] < self.ALPHA:
                    lines.append(f"  Conclusion: significant difference at alpha={self.ALPHA}")
                else:
                    lines.append(f"  Conclusion: no significant difference at alpha={self.ALPHA}")
        lines.append("")
        lines.append("Department analysis: winner ratio vs. department headcount ratio")
        header = f"  {'Dept':<8}{'Headcount':>10}{'Headcount%':>12}{'Winners':>10}{'Winner%':>10}{'Diff':>10}"
        lines.append(header)
        for dept, count, pop_ratio, wc, win_ratio, diff in self._department_rows(employees):
            lines.append(
                f"  {dept:<8}{count:>10}{pop_ratio:>12.2%}{wc:>10}{win_ratio:>10.2%}{diff:>+10.2%}"
            )
        return "\n".join(lines)

    def _results_section(self):
        lines = ["===== Draw Results ====="]
        if not self.results:
            lines.append("No draw results.")
            return "\n".join(lines)
        for name, winners in self.results.items():
            lines.append(f"[{name}] {len(winners)} winner(s)")
            for idx, emp in enumerate(winners, start=1):
                lines.append(
                    f"  {idx}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {emp['employee_id'][:2]} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months"
                )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def display_fairness_report(self, employees):
        print()
        print(self._fairness_section(employees))
        print()

    def generate_report_content(self, employees):
        header = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        return "\n".join(
            header
            + [self._results_section(), "", self._fairness_section(employees), ""]
        )

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self.file_utils.make_timestamp_path("lottery_report")
        return self.file_utils.write_text_file(path, content)
