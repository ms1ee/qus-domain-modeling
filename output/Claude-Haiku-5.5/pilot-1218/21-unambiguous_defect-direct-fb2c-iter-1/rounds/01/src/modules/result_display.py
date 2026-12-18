"""Result presentation, fairness analysis and report generation."""

import datetime
import math

from utils.file_utils import FileUtils
from utils.stats import chi_square_gof_test


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    PRIZE_COLORS = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}  # red, blue, green
    RESET = "\033[0m"
    ALPHA = 0.05

    def __init__(self, file_utils: FileUtils = None):
        self._results = {}
        self._file_utils = file_utils or FileUtils()

    def set_results(self, results):
        """results: dict prize name -> list of employees, as returned by execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self) -> bool:
        return bool(self._results)

    @staticmethod
    def department_of(employee_id) -> str:
        return str(employee_id)[:2]

    # ------------------------------------------------------------ results
    def display_results(self, use_color: bool = True) -> None:
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("No draw results available.")
            return
        print("\n=== Draw Results ===")
        for index, (name, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS.get(index, "") if use_color else ""
            reset = self.RESET if color else ""
            print(f"{color}=== {name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print("  No winners (draw terminated or no candidates).")
            else:
                for line in self._table_lines(winners):
                    print(f"{color}{line}{reset}")
            print()

    def _table_lines(self, winners) -> list:
        header = (
            f"{'No.':<5}{'Name':<16}{'Employee ID':<14}"
            f"{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}"
        )
        lines = [header]
        for index, emp in enumerate(winners, start=1):
            lines.append(
                f"{index:<5}{emp['name']:<16}{str(emp['employee_id']):<14}"
                f"{self.department_of(emp['employee_id']):<6}"
                f"{emp['score']:<8}{emp['tenure']:<10}"
            )
        return lines

    def _plain_results_lines(self) -> list:
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for name, winners in self._results.items():
            lines.append(f"--- {name} ({len(winners)} winner(s)) ---")
            if not winners:
                lines.append("  No winners (draw terminated or no candidates).")
            else:
                lines.extend(self._table_lines(winners))
            lines.append("")
        return lines

    # ------------------------------------------------------------ statistics helpers
    @staticmethod
    def _two_sided_z_test(sample_mean: float, mu: float, sigma: float, n: int):
        """Two-sided one-sample Z-test with known population standard deviation.

        Returns (z, p_value). p-value uses the standard normal distribution.
        """
        if n < 1:
            return None, None
        if sigma == 0:
            if sample_mean == mu:
                return 0.0, 1.0
            return math.inf, 0.0
        z = (sample_mean - mu) / (sigma / math.sqrt(n))
        p = math.erfc(abs(z) / math.sqrt(2.0))
        return z, p

    # ------------------------------------------------------------ fairness
    def _all_winner_entries(self) -> list:
        return [emp for winners in self._results.values() for emp in winners]

    def _fairness_lines(self, employees) -> list:
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available for fairness analysis.")
            return lines

        winners = self._all_winner_entries()
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Total winning entries: {len(winners)}")
        if not winners:
            lines.append("No winners to analyze.")
            lines.append("Randomness check result: NOT APPLICABLE (no winners).")
            return lines

        # Test 1: mean participation points of winners vs overall mean (Z-test).
        overall_scores = [emp["score"] for emp in employees]
        overall_n = len(overall_scores)
        overall_mean = sum(overall_scores) / overall_n
        overall_sigma = math.sqrt(
            sum((x - overall_mean) ** 2 for x in overall_scores) / overall_n
        )
        winner_scores = [emp["score"] for emp in winners]
        winner_mean = sum(winner_scores) / len(winner_scores)

        lines.append("")
        lines.append("[1] Participation points: winners vs. overall mean (Z-test, two-sided)")
        lines.append(f"  Overall mean points : {overall_mean:.2f} (std {overall_sigma:.2f})")
        lines.append(f"  Winners mean points : {winner_mean:.2f} (n = {len(winner_scores)})")
        z_stat, p_mean = self._two_sided_z_test(
            winner_mean, overall_mean, overall_sigma, len(winner_scores)
        )
        if p_mean is None:
            lines.append("  Not enough winning entries for the test.")
            mean_ok = True
        else:
            lines.append(f"  z = {z_stat:.4f}, p-value = {p_mean:.4f}")
            mean_ok = p_mean >= self.ALPHA
            lines.append(
                "  Result: no significant difference from the overall mean."
                if mean_ok
                else "  Result: significant difference from the overall mean."
            )

        # Test 2: department winner ratios vs department proportions (chi-squared).
        total_employees = len(employees)
        total_winners = len(winners)
        dept_employees = {}
        for emp in employees:
            dept = self.department_of(emp["employee_id"])
            dept_employees[dept] = dept_employees.get(dept, 0) + 1
        dept_winners = {dept: 0 for dept in dept_employees}
        for emp in winners:
            dept = self.department_of(emp["employee_id"])
            dept_winners[dept] = dept_winners.get(dept, 0) + 1

        depts = sorted(dept_employees)
        observed = [dept_winners[d] for d in depts]
        expected = [total_winners * dept_employees[d] / total_employees for d in depts]

        lines.append("")
        lines.append("[2] Department winner ratio vs. department proportion (chi-squared test)")
        lines.append(
            f"  {'Dept':<6}{'Employees':<12}{'Emp share':<12}"
            f"{'Winners':<10}{'Win share':<12}{'Expected':<10}"
        )
        for d, obs, exp in zip(depts, observed, expected):
            emp_share = dept_employees[d] / total_employees
            win_share = obs / total_winners
            lines.append(
                f"  {d:<6}{dept_employees[d]:<12}{emp_share * 100:<11.2f}%"
                f"{obs:<10}{win_share * 100:<11.2f}%{exp:<10.2f}"
            )

        chi2, df, p_dept = chi_square_gof_test(observed, expected)
        if p_dept is None:
            lines.append("  Only one department present; the test is not applicable.")
            dept_ok = True
        else:
            lines.append(f"  chi-squared = {chi2:.4f}, df = {df}, p-value = {p_dept:.4f}")
            if any(e < 5 for e in expected):
                lines.append("  Note: some expected counts are below 5; the p-value is approximate.")
            dept_ok = p_dept >= self.ALPHA
            lines.append(
                "  Result: winner ratios are consistent with department proportions."
                if dept_ok
                else "  Result: winner ratios deviate significantly from department proportions."
            )

        lines.append("")
        lines.append(
            "Note: points- or tenure-weighted prizes are designed to favor higher values, "
            "so a significant mean difference is expected for those prizes."
        )
        reasonable = mean_ok and dept_ok
        lines.append("")
        lines.append(f"Randomness check result: {'PASS' if reasonable else 'FAIL'}")
        lines.append(
            "Conclusion: REASONABLE - the draw results look statistically reasonable (alpha = 0.05)."
            if reasonable
            else "Conclusion: REVIEW RECOMMENDED - a significant deviation was detected (alpha = 0.05)."
        )
        return lines

    def display_fairness_report(self, employees) -> None:
        """Print the fairness report to the terminal."""
        print()
        print("\n".join(self._fairness_lines(employees)))
        print()

    # ------------------------------------------------------------ report files
    def generate_report_content(self, employees) -> str:
        """Plain-text content of the TXT report (no color codes)."""
        now = datetime.datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._plain_results_lines())
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        """Save the report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path("lottery_report")
        self._file_utils.write_text(path, content)
        return path
