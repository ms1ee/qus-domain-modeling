from collections import Counter

from modules.employee_manager import EmployeeManager
from utils.file_utils import FileUtils
from utils.stats import chi_square_sf, chi_square_statistic, mean, z_test_mean


RESET = "\033[0m"
RED = "\033[91m"
BLUE = "\033[94m"
GREEN = "\033[92m"

# Color by prize tier (position in the draw order): 1st red, 2nd blue, 3rd green.
TIER_COLORS = {0: RED, 1: BLUE, 2: GREEN}

SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Statistically inconsistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays lottery results and fairness reports, and saves them to TXT."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.results = {}
        self.prize_order = []

    def set_results(self, results):
        self.results = dict(results) if results else {}
        self.prize_order = list(self.results.keys())

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def _result_lines(self, use_color):
        lines = []
        for tier, prize_name in enumerate(self.prize_order):
            color = TIER_COLORS.get(tier) if use_color else None
            winners = self.results[prize_name]
            header = f"--- {prize_name} ({len(winners)} winner(s)) ---"
            lines.append(f"{color}{header}{RESET}" if color else header)
            if not winners:
                lines.append("  (no winners - draw was terminated or no eligible candidates)")
            for idx, emp in enumerate(winners, 1):
                row = (
                    f"  {idx}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {self._department(emp)} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months"
                )
                lines.append(f"{color}{row}{RESET}" if color else row)
            lines.append("")
        if not lines:
            lines.append("No lottery results available.")
        return lines

    def display_results(self, use_color=True):
        for line in self._result_lines(use_color):
            print(line)

    # ------------------------------------------------------------------ #
    # Fairness report
    # ------------------------------------------------------------------ #
    def _unique_winners(self):
        seen = set()
        winners = []
        for prize_name in self.prize_order:
            for emp in self.results[prize_name]:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    winners.append(emp)
        return winners

    @staticmethod
    def _department(emp):
        return emp.get("department") or emp["employee_id"][:2]

    @staticmethod
    def _verdict(p_value):
        return CONSISTENT_TEXT if p_value > SIGNIFICANCE_LEVEL else INCONSISTENT_TEXT

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._unique_winners()
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Total winners: {len(winners)}")
        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        # Test 1: participation points, Z-test
        all_scores = [emp["score"] for emp in employees]
        winner_scores = [emp["score"] for emp in winners]
        z_value, z_p = z_test_mean(winner_scores, all_scores)
        lines.append("")
        lines.append("[1] Participation points: mean of winners vs overall mean (Z-test)")
        lines.append(f"  Overall mean points: {mean(all_scores):.4f}")
        lines.append(f"  Winners mean points: {mean(winner_scores):.4f}")
        lines.append(f"  Z-test: Z = {z_value:.4f}, p-value = {z_p:.4f}")
        lines.append(f"  Result: {self._verdict(z_p)}")

        # Test 2: department winner ratios, chi-square test
        dept_totals = Counter(self._department(emp) for emp in employees)
        dept_wins = Counter(self._department(emp) for emp in winners)
        total_people = len(employees)
        total_winners = len(winners)

        observed = []
        expected = []
        lines.append("")
        lines.append("[2] Department winner ratios vs department proportions (Chi-square test)")
        for dept in sorted(dept_totals):
            share = dept_totals[dept] / total_people
            won = dept_wins.get(dept, 0)
            ratio = won / total_winners
            observed.append(won)
            expected.append(total_winners * share)
            lines.append(
                f"  Dept {dept}: headcount share {share * 100:.2f}%, "
                f"winner ratio {ratio * 100:.2f}% ({won} winner(s))"
            )

        chi2 = chi_square_statistic(observed, expected)
        df = len(dept_totals) - 1
        chi_p = chi_square_sf(chi2, df)
        lines.append(f"  Chi-square test: χ² = {chi2:.4f}, df = {df}, p-value = {chi_p:.4f}")
        lines.append(f"  Result: {self._verdict(chi_p)}")
        return lines

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    # ------------------------------------------------------------------ #
    # File output
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            "=" * 44,
            "",
            "=== Draw Results ===",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        lines.append("")
        return "\n".join(lines)

    def save_report(self, employees):
        path = self.file_utils.build_output_path()
        content = self.generate_report_content(employees)
        self.file_utils.write_text(path, content)
        return path
