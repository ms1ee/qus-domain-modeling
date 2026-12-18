"""Result presentation, fairness report and TXT export."""

from datetime import datetime

from modules.employee_manager import EmployeeManager
from utils.file_utils import FileUtils
from utils.stats import chi_square_test, z_test_mean

RESET_COLOR = "\033[0m"
# First Prize: red, Second Prize: blue, Third Prize: green, others: default
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]
SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Not statistically consistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays draw results and the fairness report, and saves them to TXT."""

    def __init__(self):
        self.results: dict[str, list[dict]] = {}
        self.file_utils = FileUtils()

    def set_results(self, results) -> None:
        """Store results as returned by LotteryEngine.execute_lottery."""
        self.results = {name: list(winners) for name, winners in (results or {}).items()}

    # ------------------------------------------------------------ results view
    def display_results(self) -> None:
        """Print winners grouped by prize with colors per prize rank."""
        if not self.results:
            print("No draw results available.")
            return
        for line in self._result_lines(use_color=True):
            print(line)

    def _result_lines(self, use_color: bool) -> list[str]:
        lines: list[str] = []
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[index] if use_color and index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  (no winners){reset}")
            for position, winner in enumerate(winners, start=1):
                dept = EmployeeManager.get_department(winner["employee_id"])
                lines.append(
                    f"{color}  {position}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {dept} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months{reset}"
                )
            lines.append("")
        return lines

    # ---------------------------------------------------------------- fairness
    def _all_winners(self) -> list[dict]:
        return [winner for winners in self.results.values() for winner in winners]

    @staticmethod
    def _conclusion(p_value: float | None) -> str:
        if p_value is None:
            return "Not applicable"
        return CONSISTENT_TEXT if p_value > SIGNIFICANCE_LEVEL else INCONSISTENT_TEXT

    def build_fairness_lines(self, employees: list[dict]) -> list[str]:
        """Build the fairness report as text lines."""
        lines = ["==== Fairness Report ===="]
        if not employees:
            lines.append("No employee data available.")
            return lines
        winners = self._all_winners()
        if not winners:
            lines.append("No winners drawn; fairness report is not available.")
            return lines

        total = len(employees)
        lines.append(f"Total employees: {total}")
        lines.append(f"Total winner entries: {len(winners)}")

        # Test 1: participation points, Z-test
        z_result = z_test_mean(
            [winner["score"] for winner in winners],
            [employee["score"] for employee in employees],
        )
        lines.append("")
        lines.append("[Test 1] Participation points: Z-test (prize winners vs. overall)")
        lines.append(f"  Overall mean points: {z_result['population_mean']:.2f}")
        lines.append(f"  Winners mean points: {z_result['sample_mean']:.2f}")
        lines.append(f"  Z = {z_result['z']:.4f}")
        lines.append(f"  p-value = {z_result['p_value']:.4f}")
        lines.append(f"  Conclusion: {self._conclusion(z_result['p_value'])}")

        # Test 2: department distribution, chi-square
        dept_counts: dict[str, int] = {}
        for employee in employees:
            dept = EmployeeManager.get_department(employee["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        observed: dict[str, int] = {}
        for winner in winners:
            dept = EmployeeManager.get_department(winner["employee_id"])
            observed[dept] = observed.get(dept, 0) + 1
        expected = {dept: len(winners) * count / total for dept, count in dept_counts.items()}
        chi_result = chi_square_test(observed, expected)

        lines.append("")
        lines.append("[Test 2] Department distribution: Chi-square test (winners vs. headcount proportion)")
        lines.append(f"  {'Dept':<6}{'Headcount':>10}{'Share':>10}{'Expected':>11}{'Observed':>10}")
        for dept in sorted(dept_counts):
            count = dept_counts[dept]
            lines.append(
                f"  {dept:<6}{count:>10}{count / total:>10.2%}"
                f"{expected[dept]:>11.2f}{observed.get(dept, 0):>10}"
            )
        lines.append(f"  chi-square (χ²) = {chi_result['chi2']:.4f}")
        lines.append(f"  degrees of freedom = {chi_result['df']}")
        lines.append(f"  p-value = {chi_result['p_value']:.4f}")
        lines.append(f"  Conclusion: {self._conclusion(chi_result['p_value'])}")

        # Overall
        both_consistent = (
            z_result["p_value"] is not None
            and z_result["p_value"] > SIGNIFICANCE_LEVEL
            and chi_result["p_value"] > SIGNIFICANCE_LEVEL
        )
        lines.append("")
        lines.append(f"Overall conclusion: {CONSISTENT_TEXT if both_consistent else INCONSISTENT_TEXT}")
        return lines

    def display_fairness_report(self, employees: list[dict]) -> None:
        """Print the fairness report in English."""
        for line in self.build_fairness_lines(employees):
            print(line)

    # ------------------------------------------------------------------ export
    def generate_report_content(self, employees: list[dict]) -> str:
        """Full text content of the TXT result file (no color codes)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        if self.results:
            lines.extend(self._result_lines(use_color=False))
        else:
            lines.append("No draw results available.")
            lines.append("")
        lines.extend(self.build_fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: list[dict]) -> str:
        """Save results and fairness report to a TXT file. Returns its path."""
        content = self.generate_report_content(employees)
        path = self.file_utils.build_result_path()
        self.file_utils.write_text(path, content)
        return path
