"""Result presentation, fairness verification and report generation."""

from collections import Counter
from datetime import datetime

from modules.employee_manager import get_department
from modules.statistics import chi_square_gof, mean, z_test
from utils.file_utils import FileUtils

ALPHA = 0.05
RESET = "\033[0m"
PRIZE_COLORS = {
    0: "\033[91m",  # First Prize: red
    1: "\033[94m",  # Second Prize: blue
    2: "\033[92m",  # Third Prize: green
}


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    def __init__(self):
        self._results = {}

    def set_results(self, results):
        self._results = dict(results) if results else {}

    def display_results(self):
        if not self._results:
            print("暂无抽奖结果。")
            return
        print("\n=== 抽奖结果 ===")
        for line in self._results_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {self._timestamp()}",
            "",
            "DRAW RESULTS",
            "-" * 60,
        ]
        lines.extend(self._results_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        return FileUtils().save_timestamped("lottery_report", content)

    # ----- helpers -----

    @staticmethod
    def _timestamp():
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def _results_lines(self, colored):
        lines = []
        if not self._results:
            lines.append("暂无抽奖结果。")
            return lines
        for index, (prize, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS.get(index, "") if colored else ""
            reset = RESET if color else ""
            lines.append(f"{color}【{prize}】中奖人数：{len(winners)}{reset}")
            if not winners:
                lines.append("  （无中奖者：抽奖已终止或候选人不足）")
            for position, emp in enumerate(winners, 1):
                lines.append(
                    f"{color}  {position:>2}. 姓名：{emp['name']}  工号：{emp['employee_id']}  "
                    f"部门：{get_department(emp)}  积分：{emp['score']}  "
                    f"在职月数：{emp['tenure']}{reset}"
                )
            lines.append("")
        return lines

    def _unique_winners(self):
        seen = {}
        for winners in self._results.values():
            for winner in winners:
                seen.setdefault(str(winner["employee_id"]), winner)
        return list(seen.values())

    def _fairness_lines(self, employees):
        lines = ["FAIRNESS REPORT", "=" * 60]
        if not employees:
            lines.append("No employee data available.")
            lines.append("Randomness marking: NOT EVALUATED (no employee data).")
            return lines

        winners = self._unique_winners()
        if not self._results or not winners:
            lines.append("No winners to analyze.")
            lines.append("Randomness marking: NOT EVALUATED (no winners).")
            return lines

        n_all = len(employees)
        n_win = len(winners)
        lines.append(f"Total employees: {n_all}; unique winners: {n_win}")
        lines.append("")

        # 1. Participation points: winners vs overall mean (Z-test)
        lines.append("1. Participation points: prize winners vs. overall mean (Z-test)")
        all_scores = [emp["score"] for emp in employees]
        win_scores = [emp["score"] for emp in winners]
        overall_mean = mean(all_scores)
        winners_mean = mean(win_scores)
        lines.append(f"   Overall mean points: {overall_mean:.2f}")
        lines.append(f"   Winners mean points: {winners_mean:.2f}")
        if n_win < 2:
            points_ok = True
            lines.append("   Insufficient winners for a Z-test (at least 2 required).")
        else:
            z_stat, p_value = z_test(win_scores, overall_mean)
            points_ok = p_value >= ALPHA
            lines.append(f"   Z-test: z = {z_stat:.4f}, p-value = {p_value:.4f}")
            lines.append(
                "   Result: " + ("no significant difference" if points_ok
                                 else "significant difference")
            )
        lines.append("")

        # 2. Department winner ratio vs department proportion (Chi-squared Test)
        lines.append("2. Department winner ratio vs. department proportion (Chi-squared Test)")
        dept_totals = Counter(get_department(emp) for emp in employees)
        dept_wins = Counter(get_department(emp) for emp in winners)
        depts = sorted(dept_totals)
        observed = []
        expected = []
        for dept in depts:
            obs = dept_wins.get(dept, 0)
            exp = n_win * dept_totals[dept] / n_all
            observed.append(obs)
            expected.append(exp)
            lines.append(
                f"   Dept {dept}: winners {obs} ({obs / n_win * 100:.2f}%) "
                f"vs. proportion {dept_totals[dept] / n_all * 100:.2f}%"
            )
        chi2, chi_p, df = chi_square_gof(observed, expected)
        if df == 0:
            dept_ok = True
            lines.append("   Only one department present; Chi-squared Test not applicable.")
        else:
            dept_ok = chi_p >= ALPHA
            lines.append(f"   Chi-squared Test: chi2 = {chi2:.4f}, df = {df}, p-value = {chi_p:.4f}")
            lines.append(
                "   Result: " + ("no significant difference" if dept_ok
                                 else "significant difference")
            )
            if any(exp < 5 for exp in expected):
                lines.append(
                    "   Note: some expected counts are below 5; the Chi-squared "
                    "approximation may be less accurate."
                )
        lines.append("")

        lines.append(
            "Note: prizes weighted by participation points or tenure are designed to favor "
            "higher values, so deviations for such prizes are expected by design."
        )
        lines.append("")
        if points_ok and dept_ok:
            lines.append("Randomness marking: PASS - results are REASONABLE "
                         "(no statistically significant deviation, alpha = 0.05).")
        else:
            lines.append("Randomness marking: FAIL - results are NOT REASONABLE "
                         "(statistically significant deviation, alpha = 0.05); review recommended.")
        return lines
