"""Result presentation, fairness verification and report generation."""

import math
from datetime import datetime

from utils.file_utils import FileUtils


RESET = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # First: red, Second: blue, Third: green
ALPHA = 0.05


class ResultDisplay:
    """Displays draw results and generates fairness reports."""

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self.results = {name: list(winners) for name, winners in (results or {}).items()}

    # ------------------------------------------------------------------
    # Results display
    # ------------------------------------------------------------------
    @staticmethod
    def _format_winner(index, employee):
        dept = employee["employee_id"][:2]
        return (
            f"  {index}. {employee['name']} | 工号: {employee['employee_id']} | "
            f"部门: {dept} | 积分: {employee['score']} | 工龄: {employee['tenure']}个月"
        )

    def _result_lines(self, use_color):
        lines = []
        if not self.results:
            return ["尚无抽奖结果。"]
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[position] if position < len(PRIZE_COLORS) and use_color else ""
            reset = RESET if color else ""
            lines.append(f"{color}=== {prize_name} (共 {len(winners)} 人) ==={reset}")
            if not winners:
                lines.append("  本奖项无中奖者（抽奖终止或候选人不足）")
            for index, employee in enumerate(winners, start=1):
                lines.append(f"{color}{self._format_winner(index, employee)}{reset}")
            lines.append("")
        return lines

    def display_results(self):
        """Print results grouped by prize with per-prize colors."""
        for line in self._result_lines(use_color=True):
            print(line)

    # ------------------------------------------------------------------
    # Fairness computation
    # ------------------------------------------------------------------
    def _unique_winners(self):
        seen = set()
        winners = []
        for prize_winners in self.results.values():
            for employee in prize_winners:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    winners.append(employee)
        return winners

    @staticmethod
    def _normal_two_sided_p(z):
        """Two-sided p-value for a standard normal statistic."""
        return math.erfc(abs(z) / math.sqrt(2.0))

    def _score_z_test(self, employees, winners):
        """Z-test comparing winners' mean points with the overall mean."""
        n_total = len(employees)
        population_mean = sum(e["score"] for e in employees) / n_total
        if n_total > 1:
            variance = sum((e["score"] - population_mean) ** 2 for e in employees) / (n_total - 1)
        else:
            variance = 0.0
        sigma = math.sqrt(variance)
        n = len(winners)
        result = {
            "population_mean": population_mean,
            "sigma": sigma,
            "winner_count": n,
            "winner_mean": None,
            "z": None,
            "p": None,
            "note": None,
        }
        if n == 0:
            result["note"] = "No winners; Z-test not applicable."
            return result
        winner_mean = sum(w["score"] for w in winners) / n
        result["winner_mean"] = winner_mean
        if sigma == 0:
            result["note"] = "Population points variance is zero; Z-test not applicable."
            return result
        z = (winner_mean - population_mean) / (sigma / math.sqrt(n))
        result["z"] = z
        result["p"] = self._normal_two_sided_p(z)
        return result

    def _department_comparison(self, employees, winners):
        """Compare department winner ratios with department population proportions."""
        n_total = len(employees)
        population_counts = {}
        for employee in employees:
            dept = employee["employee_id"][:2]
            population_counts[dept] = population_counts.get(dept, 0) + 1
        winner_counts = {}
        for employee in winners:
            dept = employee["employee_id"][:2]
            winner_counts[dept] = winner_counts.get(dept, 0) + 1
        n_winners = len(winners)
        rows = []
        for dept in sorted(population_counts):
            pop_count = population_counts[dept]
            pop_ratio = pop_count / n_total
            win_count = winner_counts.get(dept, 0)
            win_ratio = win_count / n_winners if n_winners else 0.0
            rows.append(
                {
                    "dept": dept,
                    "headcount": pop_count,
                    "population_ratio": pop_ratio,
                    "winners": win_count,
                    "winner_ratio": win_ratio,
                    "difference": win_ratio - pop_ratio,
                }
            )
        return rows

    # ------------------------------------------------------------------
    # Report generation
    # ------------------------------------------------------------------
    def _fairness_lines(self, employees):
        winners = self._unique_winners()
        z_result = self._score_z_test(employees, winners)
        dept_rows = self._department_comparison(employees, winners)
        lines = [
            "FAIRNESS REPORT",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total employees: {len(employees)}",
            f"Unique winners: {len(winners)}",
            "",
            "[Participation Points Z-Test]",
            f"  Overall mean points: {z_result['population_mean']:.4f}",
            f"  Population std dev (sample): {z_result['sigma']:.4f}",
        ]
        if z_result["winner_mean"] is None:
            lines.append(f"  Winners' mean points: N/A")
        else:
            lines.append(f"  Winners' mean points: {z_result['winner_mean']:.4f}")
        if z_result["note"]:
            lines.append(f"  Note: {z_result['note']}")
        if z_result["z"] is not None:
            p_value = z_result["p"]
            lines.append(f"  Z statistic: {z_result['z']:.4f}")
            lines.append(f"  P-value (two-sided): {p_value:.4f}")
            if p_value < ALPHA:
                lines.append(f"  Conclusion: Significant difference detected (p < {ALPHA}).")
            else:
                lines.append(f"  Conclusion: No significant difference detected (p >= {ALPHA}).")
        lines.append("")
        lines.append("[Department Winner Ratios vs. Department Proportions]")
        lines.append(
            f"  {'Dept':<6}{'Headcount':>10}{'Dept Share':>12}{'Winners':>10}"
            f"{'Winner Share':>14}{'Diff (pp)':>12}"
        )
        for row in dept_rows:
            lines.append(
                f"  {row['dept']:<6}{row['headcount']:>10}"
                f"{row['population_ratio'] * 100:>11.2f}%"
                f"{row['winners']:>10}"
                f"{row['winner_ratio'] * 100:>13.2f}%"
                f"{row['difference'] * 100:>+12.2f}"
            )
        return lines

    def generate_report_content(self, employees):
        """Return the full text of the TXT report (results + fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "LOTTERY RESULTS",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def save_report(self, employees):
        """Save the results and fairness report to a TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self.file_utils.make_output_path("lottery_report")
        self.file_utils.write_text(path, content)
        return path
