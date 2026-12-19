"""Result presentation, fairness report and report file generation."""

from datetime import datetime

from modules.employee_manager import department_of
from utils.file_utils import FileUtils
from utils.stats import mean, z_test_mean, chi_square_goodness_of_fit


RESET_COLOR = "\033[0m"
RED = "\033[91m"
BLUE = "\033[94m"
GREEN = "\033[92m"
SIGNIFICANCE_LEVEL = 0.05


def color_for_prize(prize_name: str) -> str:
    """Terminal color: First Prize red, Second Prize blue, Third Prize green, others default."""
    lower = prize_name.lower()
    if "first" in lower or "一等" in prize_name:
        return RED
    if "second" in lower or "二等" in prize_name:
        return BLUE
    if "third" in lower or "三等" in prize_name:
        return GREEN
    return ""


class ResultDisplay:
    """Displays draw results and fairness analysis, and saves TXT reports."""

    REPORT_DIR = "output"
    REPORT_PREFIX = "lottery_results"

    def __init__(self):
        self.results = {}
        self._file_utils = FileUtils()

    def set_results(self, results) -> None:
        """Store results as returned by LotteryEngine.execute_lottery (order preserved)."""
        self.results = {name: list(winners) for name, winners in results.items()}

    def has_results(self) -> bool:
        return bool(self.results)

    # ------------------------------------------------------------ result view
    def display_results(self, use_color: bool = True) -> None:
        """Print winners grouped by prize with per-prize colors."""
        if not self.results:
            print("No draw results available. Please run the lottery first.")
            return
        print("=== Lottery Results ===")
        for prize_name, winners in self.results.items():
            color = color_for_prize(prize_name) if use_color else ""
            reset = RESET_COLOR if color else ""
            print(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                print("  No winners (draw terminated or no candidates).")
                print()
                continue
            print(
                f"  {'No.':<5}{'Name':<12}{'Employee ID':<14}{'Department':<12}"
                f"{'Points':<8}{'Tenure(m)':<10}"
            )
            for index, winner in enumerate(winners, start=1):
                row = (
                    f"  {index:<5}{winner['name']:<12}{winner['employee_id']:<14}"
                    f"{department_of(winner['employee_id']):<12}{winner['score']:<8}"
                    f"{winner['tenure']:<10}"
                )
                print(f"{color}{row}{reset}")
            print()

    # ------------------------------------------------------------- fairness
    def _unique_winners(self) -> list:
        seen = set()
        unique = []
        for winners in self.results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _build_fairness_lines(self, employees) -> list:
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._unique_winners()
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Total unique winners: {len(winners)}")
        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        population_scores = [e["score"] for e in employees]
        winner_scores = [w["score"] for w in winners]
        lines.append(f"Overall mean participation points: {mean(population_scores):.4f}")
        lines.append(f"Winners' mean participation points: {mean(winner_scores):.4f}")

        verdicts = []

        lines.append("")
        lines.append("Z-test (winners' mean points vs. overall mean):")
        z_result = z_test_mean(winner_scores, population_scores)
        if z_result is None:
            lines.append("  Not applicable (no data or zero population standard deviation).")
        else:
            z_stat, z_p = z_result
            lines.append(f"  Z statistic: {z_stat:.4f}")
            lines.append(f"  P-value (two-sided): {z_p:.4f}")
            if z_p < SIGNIFICANCE_LEVEL:
                lines.append("  Conclusion: Significant difference at the 0.05 level.")
            else:
                lines.append("  Conclusion: No significant difference at the 0.05 level.")
            verdicts.append(z_p >= SIGNIFICANCE_LEVEL)

        lines.append("")
        lines.append("Department comparison (winner ratio vs. department proportion):")
        lines.append(
            f"  {'Dept':<8}{'Employees':<12}{'Emp. %':>10}{'Winners':<10}{'Winner %':>11}{'Diff (pp)':>12}"
        )
        population_counts = {}
        for employee in employees:
            dept = department_of(employee["employee_id"])
            population_counts[dept] = population_counts.get(dept, 0) + 1
        winner_counts = {}
        for winner in winners:
            dept = department_of(winner["employee_id"])
            winner_counts[dept] = winner_counts.get(dept, 0) + 1

        total_employees = len(employees)
        total_winners = len(winners)
        departments = sorted(set(population_counts) | set(winner_counts))
        for dept in departments:
            pop_count = population_counts.get(dept, 0)
            win_count = winner_counts.get(dept, 0)
            pop_ratio = pop_count / total_employees
            win_ratio = win_count / total_winners
            diff = (win_ratio - pop_ratio) * 100
            lines.append(
                f"  {dept:<8}{pop_count:<12}{pop_ratio * 100:>9.2f}%"
                f"{win_count:<10}{win_ratio * 100:>10.2f}%{diff:>+12.2f}"
            )

        lines.append("")
        lines.append("Chi-squared goodness-of-fit test (winner counts vs. department proportions):")
        observed = [winner_counts.get(dept, 0) for dept in departments]
        expected_probs = [population_counts.get(dept, 0) / total_employees for dept in departments]
        chi_result = chi_square_goodness_of_fit(observed, expected_probs)
        if chi_result is None:
            lines.append("  Not applicable (fewer than two departments with expected winners).")
        else:
            chi_stat, dof, chi_p = chi_result
            lines.append(f"  Chi-squared statistic: {chi_stat:.4f}")
            lines.append(f"  Degrees of freedom: {dof}")
            lines.append(f"  P-value: {chi_p:.4f}")
            if chi_p < SIGNIFICANCE_LEVEL:
                lines.append("  Conclusion: Winner distribution deviates significantly from department proportions.")
            else:
                lines.append("  Conclusion: No significant deviation from department proportions.")
            verdicts.append(chi_p >= SIGNIFICANCE_LEVEL)

        lines.append("")
        if not verdicts:
            verdict = "NOT EVALUABLE"
        elif all(verdicts):
            verdict = "PASS"
        else:
            verdict = "FAIL"
        lines.append(
            f"Randomness verdict (Z-test and chi-squared, alpha = {SIGNIFICANCE_LEVEL}): {verdict}"
        )
        return lines

    def display_fairness_report(self, employees) -> None:
        """Print the fairness report in English."""
        print("\n".join(self._build_fairness_lines(employees)))

    # -------------------------------------------------------------- report file
    def generate_report_content(self, employees) -> str:
        """Return the full TXT report: draw results followed by the fairness report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=== Draw Results ===",
        ]
        if not self.results:
            lines.append("No draw results available.")
        for prize_name, winners in self.results.items():
            lines.append(f"--- {prize_name} ({len(winners)} winner(s)) ---")
            if not winners:
                lines.append("  No winners.")
            for index, winner in enumerate(winners, start=1):
                lines.append(
                    f"  {index}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Department: {department_of(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months"
                )
            lines.append("")
        lines.extend(self._build_fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        """Save the report as a uniquely named TXT file under output/ and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamp_path(self.REPORT_DIR, self.REPORT_PREFIX)
        return self._file_utils.write_text(path, content)
