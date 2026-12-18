"""Result presentation, fairness report and TXT export."""

import os
from datetime import datetime

from modules.employee_manager import department_code
from utils.file_utils import FileUtils
from utils.stats_utils import mean, sample_std, z_test_mean, chi_square_test


SIGNIFICANCE_LEVEL = 0.05
ANSI_RESET = "\033[0m"
RANK_COLORS = {
    0: "\033[31m",  # First prize: red
    1: "\033[34m",  # Second prize: blue
    2: "\033[32m",  # Third prize: green
}


class ResultDisplay:
    """Shows draw results and fairness reports, and saves them to TXT."""

    def __init__(self, file_utils=None):
        if os.name == "nt":
            os.system("")  # enables ANSI escape handling in Windows terminals
        self._file_utils = file_utils or FileUtils()
        self._results = {}

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def display_results(self, use_color=True):
        if not self._results:
            print("No draw results available.")
            return
        print("\n=== Draw Results ===")
        for rank, (prize_name, winners) in enumerate(self._results.items()):
            color = RANK_COLORS.get(rank) if use_color else None
            header = f"=== {prize_name} ({len(winners)} winner(s)) ==="
            self._print_colored(header, color)
            if not winners:
                print("  No winners (draw was terminated for this prize).")
            for index, winner in enumerate(winners, start=1):
                self._print_colored(self._format_winner(index, winner), color)
            print()

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        now = datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            f"Total employees in list: {len(employees)}",
            "",
            "Draw Results",
            "============",
        ]
        if not self._results:
            lines.append("No draw results available.")
        for rank, (prize_name, winners) in enumerate(self._results.items()):
            lines.append(f"=== {prize_name} ({len(winners)} winner(s)) ===")
            if not winners:
                lines.append("  No winners (draw was terminated for this prize).")
            for index, winner in enumerate(winners, start=1):
                lines.append(self._format_winner(index, winner))
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._file_utils.save_text_file(content, directory=os.getcwd(), when=datetime.now())
        print(f"Results saved to: {path}")
        return path

    # ----- Internal helpers ----------------------------------------------

    @staticmethod
    def _print_colored(text, color):
        if color:
            print(f"{color}{text}{ANSI_RESET}")
        else:
            print(text)

    @staticmethod
    def _format_winner(index, winner):
        return (
            f"  {index}. Name: {winner['name']} | ID: {winner['employee_id']} | "
            f"Department: {department_code(winner['employee_id'])} | "
            f"Points: {winner['score']} | Length of employment: {winner['tenure']} months"
        )

    def _all_winners(self):
        return [w for winners in self._results.values() for w in winners]

    @staticmethod
    def _verdict(p_value):
        if p_value > SIGNIFICANCE_LEVEL:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness"

    def _evaluate(self, employees):
        winners = self._all_winners()
        if not winners or not employees:
            return None

        winner_scores = [w["score"] for w in winners]
        all_scores = [e["score"] for e in employees]
        z_value, p_z = z_test_mean(winner_scores, all_scores)

        total = len(employees)
        winner_count = len(winners)

        headcount = {}
        for employee in employees:
            code = department_code(employee["employee_id"])
            headcount[code] = headcount.get(code, 0) + 1
        codes = sorted(headcount)

        observed_counts = {code: 0 for code in codes}
        for winner in winners:
            observed_counts[department_code(winner["employee_id"])] += 1

        observed = [observed_counts[code] for code in codes]
        expected = [winner_count * headcount[code] / total for code in codes]
        chi2_value, p_chi, df = chi_square_test(observed, expected)

        departments = []
        for code, obs, exp in zip(codes, observed, expected):
            departments.append({
                "code": code,
                "headcount": headcount[code],
                "ratio": headcount[code] / total,
                "observed": obs,
                "expected": exp,
            })

        consistent = p_z > SIGNIFICANCE_LEVEL and p_chi > SIGNIFICANCE_LEVEL
        return {
            "winner_count": winner_count,
            "winner_mean": mean(winner_scores),
            "overall_mean": mean(all_scores),
            "overall_std": sample_std(all_scores),
            "z": z_value,
            "p_z": p_z,
            "departments": departments,
            "chi2": chi2_value,
            "df": df,
            "p_chi": p_chi,
            "consistent": consistent,
        }

    def _fairness_lines(self, employees):
        evaluation = self._evaluate(employees)
        lines = ["", "Fairness Report", "=" * 40]
        if evaluation is None:
            lines.append("No winners to evaluate.")
            return lines

        lines.append(f"Winner entries evaluated: {evaluation['winner_count']}")
        lines.append(
            f"Mean participation points of winners: {evaluation['winner_mean']:.4f}"
        )
        lines.append(
            f"Mean participation points of all employees: {evaluation['overall_mean']:.4f}"
        )
        lines.append("")
        lines.append("Z-test (winner points vs. overall mean):")
        lines.append(f"  z = {evaluation['z']:.4f}, p-value = {evaluation['p_z']:.4f}")
        lines.append(f"  Result: {self._verdict(evaluation['p_z'])}")
        lines.append("")
        lines.append("Department winner ratios vs. department proportions:")
        for dept in evaluation["departments"]:
            lines.append(
                f"  Dept {dept['code']}: headcount {dept['headcount']} "
                f"({dept['ratio'] * 100:.2f}%), winners {dept['observed']}, "
                f"expected {dept['expected']:.2f}"
            )
        lines.append("")
        lines.append("Chi-square test (department distribution):")
        lines.append(
            f"  Chi2 = {evaluation['chi2']:.4f}, df = {evaluation['df']}, "
            f"p-value = {evaluation['p_chi']:.4f}"
        )
        lines.append(f"  Result: {self._verdict(evaluation['p_chi'])}")
        lines.append("")
        if evaluation["consistent"]:
            lines.append("Overall: Statistically consistent with randomness")
        else:
            lines.append("Overall: Not statistically consistent with randomness (a test p-value <= 0.05)")
        return lines
