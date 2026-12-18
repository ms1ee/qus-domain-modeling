"""Result presentation, fairness report and TXT export."""

from modules.employee_manager import department_of
from utils.colors import colorize
from utils.file_utils import FileUtils
from utils.stats import mean, z_test_mean, chi_square_test


ALPHA = 0.05
PRIZE_COLORS = ("red", "blue", "green")


class ResultDisplay:
    """Displays draw results and fairness reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (dict: prize name -> list of winners)."""
        self._results = dict(results) if results else {}

    def display_results(self):
        """Print winners grouped by prize with colors per prize rank."""
        for line in self._result_lines(use_color=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full plain-text report (results + fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery System - Draw Report",
            "=" * 60,
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_report(content)

    def _result_lines(self, use_color):
        lines = ["==== Draw Results ===="]
        if not self._results:
            lines.append("No draw results available.")
            return lines

        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else "default"
            header = f"[{prize_name}] - {len(winners)} winner(s)"
            group = [header]
            if not winners:
                group.append("  (No winners)")
            for i, winner in enumerate(winners, start=1):
                group.append(
                    f"  {i}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Department: {department_of(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months"
                )
            for line in group:
                lines.append(colorize(line, color) if use_color else line)
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        lines = ["==== Fairness Report ===="]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winner_ids = {
            winner["employee_id"]
            for winners in self._results.values()
            for winner in winners
        }
        sample = [e for e in employees if e["employee_id"] in winner_ids]

        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Unique winners: {len(sample)}")
        if not sample:
            lines.append("No winners to analyze.")
            return lines

        verdicts = []

        # Z-test on participation points.
        lines.append("")
        lines.append("1. Z-test: participation points of winners vs. overall mean")
        population_scores = [e["score"] for e in employees]
        sample_scores = [e["score"] for e in sample]
        z_result = z_test_mean(sample_scores, population_scores)
        if z_result is None:
            lines.append("   Not applicable (insufficient data or zero variance).")
        else:
            z_value, z_p = z_result
            lines.append(f"   Overall mean points: {mean(population_scores):.2f}")
            lines.append(f"   Winners mean points: {mean(sample_scores):.2f}")
            lines.append(f"   z = {z_value:.4f}, p-value = {z_p:.4f}")
            lines.append(f"   Result: {self._verdict(z_p)}")
            verdicts.append(z_p > ALPHA)

        # Chi-square test on department ratios.
        lines.append("")
        lines.append("2. Chi-square test: department winner ratios vs. department proportions")
        dept_totals = {}
        for e in employees:
            dept = department_of(e["employee_id"])
            dept_totals[dept] = dept_totals.get(dept, 0) + 1
        dept_winners = {}
        for e in sample:
            dept = department_of(e["employee_id"])
            dept_winners[dept] = dept_winners.get(dept, 0) + 1

        total_employees = len(employees)
        total_winners = len(sample)
        depts = sorted(dept_totals)
        observed = [dept_winners.get(d, 0) for d in depts]
        proportions = [dept_totals[d] / total_employees for d in depts]

        for dept, obs, prop in zip(depts, observed, proportions):
            lines.append(
                f"   Department {dept}: winners {obs} ({obs / total_winners:.2%}) "
                f"vs. headcount share {prop:.2%}"
            )

        chi_result = chi_square_test(observed, proportions)
        if chi_result is None:
            lines.append("   Not applicable (fewer than two departments).")
        else:
            chi2, df, chi_p = chi_result
            lines.append(f"   chi2 = {chi2:.4f}, df = {df}, p-value = {chi_p:.4f}")
            lines.append(f"   Result: {self._verdict(chi_p)}")
            verdicts.append(chi_p > ALPHA)

        lines.append("")
        if verdicts and all(verdicts):
            lines.append("Overall conclusion: Statistically consistent with randomness")
        elif verdicts:
            lines.append("Overall conclusion: Statistically inconsistent with randomness (p <= 0.05 in at least one test)")
        else:
            lines.append("Overall conclusion: Not applicable")
        return lines

    @staticmethod
    def _verdict(p_value):
        if p_value > ALPHA:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"
