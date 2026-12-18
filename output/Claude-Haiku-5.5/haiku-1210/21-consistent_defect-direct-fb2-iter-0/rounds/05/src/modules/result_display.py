import math
import os
from collections import Counter
from datetime import datetime

from modules.employee_manager import get_department
from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_sf, mean, normal_two_sided_p, population_std

RESET = "\033[0m"
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # First: red, Second: blue, Third: green
SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Statistically inconsistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays draw results, fairness reports, and saves TXT reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = dict(results) if results else {}

    def display_results(self):
        if not self._results:
            print("No draw results yet.")
            return
        for line in self._results_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        lines.extend(self._results_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        filename = self._file_utils.build_result_filename(datetime.now())
        path = os.path.join(os.getcwd(), filename)
        self._file_utils.write_text(path, content)
        return path

    # ----- helpers -----

    def _color_for(self, index, colored):
        if not colored or index >= len(PRIZE_COLORS):
            return "", ""
        return PRIZE_COLORS[index], RESET

    def _results_lines(self, colored):
        lines = ["========== Draw Results =========="]
        if not self._results:
            lines.append("(no results)")
            return lines
        header = f"{'No.':>4}  {'Name':<12} {'Employee ID':<12} {'Dept':<6} {'Points':>8} {'Tenure(m)':>10}"
        for index, (prize_name, winners) in enumerate(self._results.items()):
            start, end = self._color_for(index, colored)
            lines.append(f"{start}--- {prize_name} ({len(winners)} winner(s)) ---{end}")
            if not winners:
                lines.append(f"{start}(no winners){end}")
                continue
            lines.append(f"{start}{header}{end}")
            for number, winner in enumerate(winners, start=1):
                row = (
                    f"{number:>4}  {str(winner['name']):<12} {str(winner['employee_id']):<12} "
                    f"{get_department(winner['employee_id']):<6} {winner['score']:>8} {winner['tenure']:>10}"
                )
                lines.append(f"{start}{row}{end}")
        return lines

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    @staticmethod
    def _conclusion(p_value):
        return CONSISTENT_TEXT if p_value > SIGNIFICANCE_LEVEL else INCONSISTENT_TEXT

    def _fairness_lines(self, employees):
        lines = ["========== Fairness Report =========="]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._unique_winners()
        total_n = len(employees)
        lines.append(f"Total employees: {total_n}")
        lines.append(f"Total winners: {len(winners)}")
        if not winners:
            lines.append("No winners to analyze.")
            return lines

        # Z-test: mean participation points of winners vs overall mean
        all_scores = [e["score"] for e in employees]
        population_mean = mean(all_scores)
        sigma = population_std(all_scores)
        winner_scores = [w["score"] for w in winners]
        n_winners = len(winner_scores)
        winners_mean = mean(winner_scores)

        if sigma == 0:
            z_value = 0.0 if winners_mean == population_mean else math.inf
            p_value = 1.0 if winners_mean == population_mean else 0.0
        else:
            z_value = (winners_mean - population_mean) / (sigma / math.sqrt(n_winners))
            p_value = normal_two_sided_p(z_value)

        z_text = "inf" if math.isinf(z_value) else f"{z_value:.4f}"
        lines.append("")
        lines.append("[1] Participation points: Z-test (winners vs. overall)")
        lines.append(f"  Overall mean points: {population_mean:.4f}")
        lines.append(f"  Winners mean points: {winners_mean:.4f}")
        lines.append(f"  Z = {z_text}")
        lines.append(f"  p-value = {p_value:.4f}")
        lines.append(f"  Conclusion: {self._conclusion(p_value)}")

        # Chi-square: department winner ratio vs department proportion
        dept_total = Counter(get_department(e["employee_id"]) for e in employees)
        dept_won = Counter(get_department(w["employee_id"]) for w in winners)
        chi2 = 0.0
        rows = []
        for dept in sorted(dept_total):
            headcount = dept_total[dept]
            proportion = headcount / total_n
            expected = n_winners * proportion
            observed = dept_won.get(dept, 0)
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
            ratio = observed / n_winners
            rows.append((dept, headcount, proportion * 100.0, expected, observed, ratio * 100.0))
        df = len(dept_total) - 1
        chi_p = chi_square_sf(chi2, df)

        lines.append("")
        lines.append("[2] Department ratio: Chi-square test (winners vs. headcount proportion)")
        lines.append(
            f"  {'Dept':<6} {'Headcount':>9} {'Prop(%)':>9} {'Expected':>10} {'Winners':>8} {'Win(%)':>8}"
        )
        for dept, headcount, prop_pct, expected, observed, ratio_pct in rows:
            lines.append(
                f"  {dept:<6} {headcount:>9} {prop_pct:>9.2f} {expected:>10.2f} {observed:>8} {ratio_pct:>8.2f}"
            )
        lines.append(f"  chi-square = {chi2:.4f}")
        lines.append(f"  degrees of freedom = {df}")
        lines.append(f"  p-value = {chi_p:.4f}")
        lines.append(f"  Conclusion: {self._conclusion(chi_p)}")
        lines.append("=====================================")
        return lines
