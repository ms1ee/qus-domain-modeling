"""Result presentation, fairness report generation and TXT export."""

import datetime
import sys
from collections import Counter

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_test, mean, z_test_mean

RESET_COLOR = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # First red, Second blue, Third green
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results, fairness reports and saves them to TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()
        self._use_color = sys.stdout.isatty()

    def set_results(self, results):
        """results: dict prize name -> list of employee dicts, in prize order."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    # ------------------------------------------------------------ results view
    def display_results(self):
        """Print winners grouped by prize with prize-specific colors."""
        if not self._results:
            print("暂无抽奖结果。")
            return
        for line in self._result_lines(colored=self._use_color):
            print(line)

    def _color_for(self, position):
        if position < len(PRIZE_COLORS):
            return PRIZE_COLORS[position]
        return ""

    def _result_lines(self, colored):
        lines = []
        header = f"{'No.':<5}{'Name':<12}{'Employee ID':<14}{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}"
        for position, (prize, winners) in enumerate(self._results.items()):
            color = self._color_for(position) if colored else ""
            reset = RESET_COLOR if color else ""
            lines.append("")
            lines.append(f"{color}=== {prize} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  (no winners){reset}")
                continue
            lines.append(f"{color}{header}{reset}")
            for idx, emp in enumerate(winners, 1):
                lines.append(
                    f"{color}{idx:<5}{emp['name']:<12}{emp['employee_id']:<14}"
                    f"{emp['employee_id'][:2]:<6}{emp['score']:<8}{emp['tenure']:<10}{reset}"
                )
        return lines

    # --------------------------------------------------------- fairness report
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full TXT report text (results + fairness report)."""
        now = datetime.datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.extend(self._fairness_lines(employees, now))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the TXT report and return its absolute path."""
        file_name = self._file_utils.build_result_file_name()
        content = self.generate_report_content(employees)
        return self._file_utils.write_text(file_name, content)

    def _fairness_lines(self, employees, now=None):
        now = now or datetime.datetime.now()
        lines = ["", "=== Fairness Report ===", f"Generated at: {now:%Y-%m-%d %H:%M:%S}"]

        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = [w for group in self._results.values() for w in group]
        if not winners:
            lines.append("No winners available for evaluation.")
            return lines

        all_scores = [e["score"] for e in employees]
        winner_scores = [w["score"] for w in winners]
        overall_mean = mean(all_scores)
        winner_mean = mean(winner_scores)
        z_stat, p_z = z_test_mean(winner_scores, all_scores)

        lines.append("")
        lines.append("1. Participation points: winners vs. overall (Z-test)")
        lines.append(f"   Winner mean points : {winner_mean:.4f}")
        lines.append(f"   Overall mean points: {overall_mean:.4f}")
        lines.append(f"   Z statistic        : {z_stat:.4f}")
        lines.append(f"   p-value            : {p_z:.4f}")

        total_employees = len(employees)
        total_winners = len(winners)
        dept_headcount = Counter(e["employee_id"][:2] for e in employees)
        dept_winners = Counter(w["employee_id"][:2] for w in winners)
        depts = sorted(dept_headcount)
        observed = [dept_winners.get(d, 0) for d in depts]
        expected = [total_winners * dept_headcount[d] / total_employees for d in depts]
        chi2, p_chi = chi_square_test(observed, expected)

        lines.append("")
        lines.append("2. Department winner ratio vs. headcount ratio (Chi-square test)")
        for dept, obs, exp in zip(depts, observed, expected):
            headcount_ratio = dept_headcount[dept] / total_employees
            winner_ratio = obs / total_winners
            lines.append(
                f"   Dept {dept}: headcount ratio {headcount_ratio:.2%}, "
                f"winner ratio {winner_ratio:.2%} ({obs}/{total_winners}), expected {exp:.2f}"
            )
        lines.append(f"   chi-square value   : {chi2:.4f}")
        lines.append(f"   p-value            : {p_chi:.4f}")

        consistent = p_z > SIGNIFICANCE_LEVEL and p_chi > SIGNIFICANCE_LEVEL
        lines.append("")
        if consistent:
            lines.append("Conclusion: Statistically consistent with randomness")
        else:
            lines.append("Conclusion: Not statistically consistent with randomness (p <= 0.05)")
        return lines
