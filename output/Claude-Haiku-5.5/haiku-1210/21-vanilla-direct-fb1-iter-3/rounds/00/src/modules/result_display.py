"""Result presentation, fairness report and TXT export."""

import datetime
from collections import Counter

from utils.file_utils import FileUtils
from utils.statistics_utils import chi_square_test, z_test_mean

PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]  # red, blue, green
RESET_COLOR = "\033[0m"
ALPHA = 0.05


class ResultDisplay:
    """Displays draw results and generates the fairness report."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._results = {}

    def set_results(self, results):
        self._results = {} if results is None else dict(results)

    @staticmethod
    def _department(emp):
        return emp["employee_id"][:2]

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for w in winners:
                if w["employee_id"] not in seen:
                    seen.add(w["employee_id"])
                    unique.append(w)
        return unique

    def _result_lines(self, use_color):
        if not self._results:
            return ["No draw results available."]
        lines = []
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if use_color and index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  (no winners drawn){reset}")
            for i, w in enumerate(winners, 1):
                lines.append(
                    f"{color}  {i}. Name: {w['name']} | ID: {w['employee_id']} | "
                    f"Dept: {self._department(w)} | Points: {w['score']} | "
                    f"Tenure: {w['tenure']} months{reset}"
                )
            lines.append("")
        return lines

    def show_results(self):
        """Print winners grouped by prize with colors."""
        print("\n".join(self._result_lines(use_color=True)))

    @staticmethod
    def _conclusion(p):
        if p > ALPHA:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ===", f"Total employees: {len(employees)}"]
        winners = self._unique_winners()
        lines.append(f"Unique winners: {len(winners)}")
        if not employees:
            lines.append("No employee data available.")
            return lines
        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        # Z-test on participation points.
        all_scores = [float(e["score"]) for e in employees]
        win_scores = [float(w["score"]) for w in winners]
        lines.append("")
        lines.append("[Z-test] Participation points: winners mean vs. overall mean")
        z = z_test_mean(win_scores, all_scores)
        if z is None:
            lines.append("  Test not applicable (no variance in participation points).")
        else:
            lines.append(f"  Overall mean: {z['population_mean']:.2f}")
            lines.append(f"  Winners mean: {z['sample_mean']:.2f}")
            lines.append(f"  Z = {z['z']:.4f}")
            lines.append(f"  p-value = {z['p']:.4f}")
            lines.append(f"  Conclusion: {self._conclusion(z['p'])}")

        # Chi-square test on department winner ratios.
        lines.append("")
        lines.append("[Chi-square test] Department winner ratio vs. department proportion")
        total_n = len(employees)
        winner_n = len(winners)
        dept_total = Counter(self._department(e) for e in employees)
        dept_win = Counter(self._department(w) for w in winners)
        depts = sorted(dept_total)
        observed = [dept_win.get(d, 0) for d in depts]
        expected = [winner_n * dept_total[d] / total_n for d in depts]
        lines.append("  Dept | Headcount | Headcount Share | Winners | Winner Ratio | Expected")
        for d, obs, exp in zip(depts, observed, expected):
            lines.append(
                f"  {d:<4} | {dept_total[d]:>9} | {dept_total[d] / total_n * 100:>14.2f}% | "
                f"{obs:>7} | {obs / winner_n * 100:>11.2f}% | {exp:>8.2f}"
            )
        chi = chi_square_test(observed, expected)
        if chi is None:
            lines.append("  Test not applicable (fewer than 2 departments).")
        else:
            lines.append(f"  chi2 = {chi['chi2']:.4f}")
            lines.append(f"  degrees of freedom = {chi['df']}")
            lines.append(f"  p-value = {chi['p']:.4f}")
            lines.append(f"  Conclusion: {self._conclusion(chi['p'])}")
        return lines

    def display_fairness_report(self, employees):
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        now = datetime.datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now.strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=== Draw Results ===",
        ]
        lines += self._result_lines(use_color=False)
        lines += self._fairness_lines(employees)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        return self._file_utils.write_report(content)
