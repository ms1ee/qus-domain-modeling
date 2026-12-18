"""Result presentation, fairness report, and report saving."""

from collections import Counter

from modules.statistics import z_test_mean, chi_square_test
from utils.file_utils import FileUtils

SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Statistically inconsistent with randomness (p <= 0.05)"

RESET_COLOR = "\033[0m"
PRIZE_COLORS = {
    0: "\033[91m",  # First Prize: red
    1: "\033[94m",  # Second Prize: blue
    2: "\033[92m",  # Third Prize: green
}


def _department(employee_id):
    return str(employee_id)[:2]


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = dict(results) if results else {}

    def has_results(self):
        return bool(self._results)

    def display_results(self, use_color=True):
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("No draw results available.")
            return

        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS.get(position, "") if use_color else ""
            reset = RESET_COLOR if color else ""
            print(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners){reset}")
            for index, emp in enumerate(winners, 1):
                print(
                    f"{color}  {index}. Name: {emp['name']} | "
                    f"ID: {emp['employee_id']} | "
                    f"Dept: {_department(emp['employee_id'])} | "
                    f"Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months{reset}"
                )
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the text content of the TXT report."""
        lines = ["Cheng Qingdao District 1 Lottery Results", ""]
        if not self._results:
            lines.append("No draw results available.")
        for position, (prize_name, winners) in enumerate(self._results.items()):
            lines.append(f"=== {prize_name} ({len(winners)} winner(s)) ===")
            if not winners:
                lines.append("  (no winners)")
            for index, emp in enumerate(winners, 1):
                lines.append(
                    f"  {index}. Name: {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {_department(emp['employee_id'])} | "
                    f"Points: {emp['score']} | Tenure: {emp['tenure']} months"
                )
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save results and fairness report to a timestamped TXT file."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_text(content)

    def _unique_winners(self):
        seen = set()
        winners = []
        for prize_winners in self._results.values():
            for emp in prize_winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    winners.append(emp)
        return winners

    @staticmethod
    def _conclusion(p_value):
        return CONSISTENT_TEXT if p_value > SIGNIFICANCE_LEVEL else INCONSISTENT_TEXT

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        employees = list(employees or [])
        winners = self._unique_winners()

        if not employees:
            lines.append("No employee data available.")
            return lines
        if not winners:
            lines.append("No winners to analyze.")
            return lines

        lines.append(f"Winners analyzed (unique): {len(winners)}")
        lines.append(f"Total employees: {len(employees)}")
        lines.append("")

        # Z-test on participation points
        z_result = z_test_mean(
            [w["score"] for w in winners],
            [e["score"] for e in employees],
        )
        lines.append("[Z-test: mean participation points of winners vs. overall]")
        lines.append(f"  Winners mean points: {z_result['sample_mean']:.4f}")
        lines.append(f"  Overall mean points: {z_result['population_mean']:.4f}")
        lines.append(f"  z = {z_result['z']:.4f}, p-value = {z_result['p_value']:.4f}")
        lines.append(f"  Conclusion: {self._conclusion(z_result['p_value'])}")
        lines.append("")

        # Chi-square test on department winner ratios
        total_by_dept = Counter(_department(e["employee_id"]) for e in employees)
        winners_by_dept = Counter(_department(w["employee_id"]) for w in winners)
        categories = sorted(total_by_dept)
        n_winners = len(winners)
        n_total = len(employees)
        observed = [winners_by_dept.get(d, 0) for d in categories]
        expected = [n_winners * total_by_dept[d] / n_total for d in categories]
        chi_result = chi_square_test(observed, expected)

        lines.append("[Chi-square test: department winner ratios vs. department proportions]")
        lines.append("  Dept | Headcount share | Winner share | Observed | Expected")
        for dept, obs, exp in zip(categories, observed, expected):
            head_share = total_by_dept[dept] / n_total
            win_share = obs / n_winners
            lines.append(
                f"  {dept:>4} | {head_share:14.2%} | {win_share:12.2%} | "
                f"{obs:8d} | {exp:8.2f}"
            )
        lines.append(
            f"  chi2 = {chi_result['chi2']:.4f}, df = {chi_result['df']}, "
            f"p-value = {chi_result['p_value']:.4f}"
        )
        lines.append(f"  Conclusion: {self._conclusion(chi_result['p_value'])}")
        lines.append("")

        overall_consistent = (
            z_result["p_value"] > SIGNIFICANCE_LEVEL
            and chi_result["p_value"] > SIGNIFICANCE_LEVEL
        )
        lines.append(
            "Overall: " + (CONSISTENT_TEXT if overall_consistent else INCONSISTENT_TEXT)
        )
        return lines
