"""Result presentation, fairness report and TXT export."""

import math
from collections import Counter
from datetime import datetime

from modules.employee_list import department_of
from utils.file_utils import FileUtils
from utils.stat_tests import chi_square_test, z_test_mean


COLOR_CODES = ["\033[31m", "\033[34m", "\033[32m"]  # First red, Second blue, Third green
COLOR_RESET = "\033[0m"
SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
NOT_CONSISTENT_TEXT = "Not statistically consistent with randomness"


class ResultDisplay:
    """Displays draw results and fairness analysis."""

    def __init__(self):
        self.results = {}

    def set_results(self, results):
        self.results = dict(results)

    def display_results(self, use_color=True):
        if not self.results:
            print("No draw results available.")
            return
        print("\n=== Draw Results ===")
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = COLOR_CODES[position] if use_color and position < len(COLOR_CODES) else ""
            reset = COLOR_RESET if color else ""
            print(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners drawn){reset}")
            for index, employee in enumerate(winners, start=1):
                print(f"{color}{self._format_row(index, employee)}{reset}")
            print()

    def display_fairness_report(self, employees):
        print("\n" + "\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "Algorithm: A-Res (weighted random sampling)",
            "",
            "=== Draw Results ===",
        ]
        if not self.results:
            lines.append("No draw results available.")
        for prize_name, winners in self.results.items():
            lines.append(f"=== {prize_name} ({len(winners)} winner(s)) ===")
            if not winners:
                lines.append("  (no winners drawn)")
            for index, employee in enumerate(winners, start=1):
                lines.append(self._format_row(index, employee))
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        file_utils = FileUtils()
        file_name = file_utils.generate_result_filename(datetime.now())
        return file_utils.write_text_file(file_name, content)

    # ----- internal helpers -----

    def _format_row(self, index, employee):
        return (
            f"{index}. {employee['name']} | ID: {employee['employee_id']} | "
            f"Dept: {department_of(employee['employee_id'])} | "
            f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
        )

    def _collect_winners(self):
        winners = []
        for winners_list in self.results.values():
            winners.extend(winners_list)
        return winners

    def _compute_fairness(self, employees):
        total = len(employees)
        all_scores = [e["score"] for e in employees]
        pop_mean = sum(all_scores) / total if total else 0.0
        pop_std = math.sqrt(sum((x - pop_mean) ** 2 for x in all_scores) / total) if total else 0.0

        winners = self._collect_winners()
        winner_count = len(winners)
        if winner_count:
            winner_mean = sum(w["score"] for w in winners) / winner_count
            z_score, p_mean = z_test_mean(winner_mean, pop_mean, pop_std, winner_count)
        else:
            winner_mean = None
            z_score, p_mean = 0.0, 1.0

        dept_totals = Counter(department_of(e["employee_id"]) for e in employees)
        win_counts = Counter(department_of(w["employee_id"]) for w in winners)
        depts = sorted(dept_totals)
        observed = [win_counts.get(d, 0) for d in depts]
        expected = [winner_count * dept_totals[d] / total if total else 0.0 for d in depts]
        chi2, df, p_chi = chi_square_test(observed, expected)

        consistent = p_mean > SIGNIFICANCE_LEVEL and p_chi > SIGNIFICANCE_LEVEL
        return {
            "total": total,
            "pop_mean": pop_mean,
            "pop_std": pop_std,
            "winner_count": winner_count,
            "winner_mean": winner_mean,
            "z": z_score,
            "p_mean": p_mean,
            "depts": depts,
            "dept_totals": dept_totals,
            "observed": observed,
            "expected": expected,
            "chi2": chi2,
            "df": df,
            "p_chi": p_chi,
            "consistent": consistent,
        }

    def _verdict(self, p_value):
        if p_value > SIGNIFICANCE_LEVEL:
            return CONSISTENT_TEXT
        return NOT_CONSISTENT_TEXT

    def _fairness_lines(self, employees):
        f = self._compute_fairness(employees)
        lines = ["=== Fairness Report ==="]
        lines.append(
            f"Overall mean participation points: {f['pop_mean']:.2f} "
            f"(employees: {f['total']}, std: {f['pop_std']:.2f})"
        )
        if f["winner_count"]:
            lines.append(
                f"Winners mean participation points: {f['winner_mean']:.2f} "
                f"(winner entries: {f['winner_count']})"
            )
        else:
            lines.append("Winners mean participation points: n/a (no winners)")
        lines.append(
            f"Z-test (winners' mean vs overall mean): z = {f['z']:.4f}, p-value = {f['p_mean']:.4f} "
            f"-> {self._verdict(f['p_mean'])}"
        )
        lines.append(
            f"Chi-square test (department winner ratios vs headcount proportions): "
            f"chi2 = {f['chi2']:.4f}, df = {f['df']}, p-value = {f['p_chi']:.4f} "
            f"-> {self._verdict(f['p_chi'])}"
        )
        lines.append("Department breakdown:")
        for dept, observed, expected in zip(f["depts"], f["observed"], f["expected"]):
            headcount = f["dept_totals"][dept]
            prop = headcount / f["total"] * 100 if f["total"] else 0.0
            win_ratio = observed / f["winner_count"] * 100 if f["winner_count"] else 0.0
            lines.append(
                f"  Dept {dept}: winners {observed} ({win_ratio:.2f}%) "
                f"vs headcount {headcount} ({prop:.2f}%), expected winners {expected:.2f}"
            )
        if f["consistent"]:
            lines.append(f"Conclusion: {CONSISTENT_TEXT}")
        else:
            lines.append(f"Conclusion: {NOT_CONSISTENT_TEXT} (p <= 0.05 in at least one test)")
        return lines
