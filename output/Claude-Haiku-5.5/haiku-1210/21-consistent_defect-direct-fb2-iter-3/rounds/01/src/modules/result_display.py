"""Result presentation, fairness verification and report generation."""

import math
from collections import Counter
from datetime import datetime
from statistics import mean, pstdev

from utils import stats_utils
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays lottery results and fairness reports."""

    # Position-based colors: First Prize red, Second Prize blue, Third Prize green.
    COLOR_CODES = ("\033[91m", "\033[94m", "\033[92m")
    RESET = "\033[0m"
    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    # ------------------------------------------------------------ public API
    def set_results(self, results):
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        self._results = dict(results) if results else {}

    def show_results(self, use_color=True):
        """Print the draw results grouped by prize with colors."""
        for line in self._result_lines(use_color=use_color):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report (English)."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full text content of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.generate_result_path(".")
        return self._file_utils.write_text(path, content)

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _department(employee):
        return str(employee["employee_id"])[:2]

    def _all_winners(self):
        winners = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    def _result_lines(self, use_color=True):
        lines = ["==== 抽奖结果 ===="]
        if not self._results:
            lines.append("暂无抽奖结果。")
            return lines

        for position, (name, winners) in enumerate(self._results.items()):
            color = ""
            if use_color and position < len(self.COLOR_CODES):
                color = self.COLOR_CODES[position]
            reset = self.RESET if color else ""

            lines.append(f"{color}【{name}】（共 {len(winners)} 人）{reset}")
            if not winners:
                lines.append(f"{color}  （无中奖者）{reset}")
                continue
            for index, employee in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {index}. 姓名: {employee['name']} | "
                    f"工号: {employee['employee_id']} | "
                    f"部门: {self._department(employee)} | "
                    f"参与积分: {employee['score']} | "
                    f"工龄: {employee['tenure']} 个月{reset}"
                )
        return lines

    def _verdict(self, p_value):
        if p_value > self.SIGNIFICANCE_LEVEL:
            return "Statistically consistent with randomness"
        return "Not statistically consistent with randomness"

    def _fairness_lines(self, employees):
        lines = ["==== Fairness Report ===="]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._all_winners()
        total_n = len(employees)
        lines.append(f"Total employees: {total_n}")
        lines.append(f"Total winning slots: {len(winners)}")
        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        # ---- Z-test on participation points
        lines.append("")
        lines.append("[1] Z-test: mean participation points of winners vs overall mean")
        all_scores = [float(e["score"]) for e in employees]
        overall_mean = mean(all_scores)
        overall_sd = pstdev(all_scores)
        winner_scores = [float(e["score"]) for e in winners]
        winner_mean = mean(winner_scores)
        n_winners = len(winner_scores)

        if overall_sd == 0:
            z_stat = 0.0
            z_p = 1.0
        else:
            z_stat = (winner_mean - overall_mean) / (overall_sd / math.sqrt(n_winners))
            z_p = stats_utils.two_tailed_p_from_z(z_stat)

        lines.append(f"  Overall mean points: {overall_mean:.4f} (std dev: {overall_sd:.4f})")
        lines.append(f"  Winners mean points: {winner_mean:.4f} (n = {n_winners})")
        lines.append(f"  Z = {z_stat:.4f}, p-value = {z_p:.4f}")
        lines.append(f"  Result: {self._verdict(z_p)}")

        # ---- Chi-square test on department distribution
        lines.append("")
        lines.append("[2] Chi-square test: department share of winners vs headcount proportion")
        headcount = Counter(self._department(e) for e in employees)
        observed = Counter(self._department(e) for e in winners)
        lines.append(f"  {'Dept':<8}{'Headcount':>10}{'Expected':>12}{'Observed':>10}")

        chi2 = 0.0
        for dept in sorted(headcount):
            expected = n_winners * headcount[dept] / total_n
            obs = observed.get(dept, 0)
            chi2 += (obs - expected) ** 2 / expected
            lines.append(f"  {dept:<8}{headcount[dept]:>10}{expected:>12.4f}{obs:>10}")

        df = len(headcount) - 1
        if df <= 0:
            chi_p = 1.0
            lines.append("  Only one department present; chi-square test is not applicable.")
        else:
            chi_p = stats_utils.chi_square_sf(chi2, df)
        lines.append(f"  chi-square = {chi2:.4f}, df = {df}, p-value = {chi_p:.4f}")
        lines.append(f"  Result: {self._verdict(chi_p)}")

        # ---- Overall conclusion
        lines.append("")
        overall_ok = z_p > self.SIGNIFICANCE_LEVEL and chi_p > self.SIGNIFICANCE_LEVEL
        conclusion = (
            "Statistically consistent with randomness"
            if overall_ok
            else "Not statistically consistent with randomness"
        )
        lines.append(f"Overall conclusion: {conclusion}")
        return lines
