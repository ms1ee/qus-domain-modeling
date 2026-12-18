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
        self._rules = {}
        self._file_utils = file_utils or FileUtils()

    def set_results(self, results, prizes=None):
        """results: dict prize name -> list of employees, as returned by execute_lottery.

        prizes (optional): the prize configurations, used to know each prize's
        weight rule for the fairness analysis. Without it, uniform weighting is assumed.
        """
        self._results = {name: list(winners) for name, winners in results.items()}
        self._rules = {}
        for prize in prizes or []:
            self._rules[prize["name"]] = prize["weight_rule"]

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
    def _weights(self, employees, rule: str) -> list:
        if rule == "equal":
            return [1.0] * len(employees)
        field = "score" if rule == "score" else "tenure"
        return [float(emp[field]) for emp in employees]

    def _expected_model(self, employees):
        """Expected behaviour of the draws under each prize's weighting rule.

        Each draw of a prize is modelled as a draw with probability
        proportional to the weight (w_i / sum w). Returns:
          expected_sum : expected sum of winners' points
          variance_sum : variance of that sum
          dept_expected: expected winner count per department
        """
        scores = [emp["score"] for emp in employees]
        expected_sum = 0.0
        variance_sum = 0.0
        dept_expected = {}
        for name, winners in self._results.items():
            q = len(winners)
            if q == 0:
                continue
            rule = self._rules.get(name, "equal")
            weights = self._weights(employees, rule)
            total_weight = sum(weights)
            if total_weight <= 0:
                weights = [1.0] * len(employees)
                total_weight = float(len(employees))
            mu = sum(w * x for w, x in zip(weights, scores)) / total_weight
            var = sum(w * (x - mu) ** 2 for w, x in zip(weights, scores)) / total_weight
            expected_sum += q * mu
            variance_sum += q * var
            for emp, w in zip(employees, weights):
                dept = self.department_of(emp["employee_id"])
                dept_expected[dept] = dept_expected.get(dept, 0.0) + q * w / total_weight
        return expected_sum, variance_sum, dept_expected

    @staticmethod
    def _two_sided_z(observed_sum: float, expected_sum: float, variance_sum: float):
        """Two-sided Z-test on a sum of independent draws. Returns (z, p_value)."""
        if variance_sum <= 0:
            if observed_sum == expected_sum:
                return 0.0, 1.0
            return math.inf, 0.0
        z = (observed_sum - expected_sum) / math.sqrt(variance_sum)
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

        expected_sum, variance_sum, dept_expected = self._expected_model(employees)

        # Test 1: mean participation points of winners vs. expected mean (Z-test).
        overall_scores = [emp["score"] for emp in employees]
        overall_mean = sum(overall_scores) / len(overall_scores)
        n_entries = len(winners)
        winner_sum = sum(emp["score"] for emp in winners)
        winner_mean = winner_sum / n_entries
        expected_mean = expected_sum / n_entries

        lines.append("")
        lines.append("[1] Participation points: winners vs. expected under prize rules (Z-test, two-sided)")
        lines.append(f"  Overall mean points          : {overall_mean:.2f}")
        lines.append(f"  Expected winners mean points : {expected_mean:.2f}")
        lines.append(f"  Observed winners mean points : {winner_mean:.2f} (n = {n_entries})")
        z_stat, p_mean = self._two_sided_z(winner_sum, expected_sum, variance_sum)
        lines.append(f"  z = {z_stat:.4f}, p-value = {p_mean:.4f}")
        mean_ok = p_mean >= self.ALPHA
        lines.append(
            "  Result: no significant difference from the expected mean."
            if mean_ok
            else "  Result: significant difference from the expected mean."
        )

        # Test 2: department winner ratios vs. expected department counts (chi-squared).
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
        expected = [dept_expected.get(d, 0.0) for d in depts]

        lines.append("")
        lines.append("[2] Department winner counts vs. expected counts (chi-squared test)")
        lines.append(
            f"  {'Dept':<6}{'Employees':<12}{'Emp share':<12}"
            f"{'Winners':<10}{'Win share':<12}{'Expected':<10}"
        )
        total_employees = len(employees)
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
                "  Result: winner counts are consistent with expected department counts."
                if dept_ok
                else "  Result: winner counts deviate significantly from expected department counts."
            )

        # Automatic marking.
        reasonable = mean_ok and dept_ok
        mark = "PASS" if reasonable else "FAIL"
        lines.append("")
        lines.append("Automatic randomness marking:")
        lines.append(f"  Mean points test     : {'PASS' if mean_ok else 'FAIL'}")
        lines.append(f"  Department test      : {'PASS' if dept_ok else 'FAIL'}")
        lines.append(f"Randomness check result: {mark}")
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
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path(FileUtils.RESULT_FILE_PREFIX)
        self._file_utils.write_text(path, content)
        return path
