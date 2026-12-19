"""Draw result presentation, fairness verification and report generation."""

import math
from collections import Counter
from datetime import datetime
import os

from modules.employee_manager import get_department
from utils.file_utils import FileUtils
from utils.stats_utils import (
    mean,
    sample_stdev,
    two_sided_p_value,
    chi_square_p_value,
)


SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and generates the fairness report."""

    RESET = "\033[0m"
    PRIZE_COLORS = ("\033[91m", "\033[94m", "\033[92m")  # red, blue, green
    ORDINAL_NAMES = ("First Prize", "Second Prize", "Third Prize")
    REPORT_PREFIX = "fairness_report"

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.results = {}

    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------------ #
    # Result views
    # ------------------------------------------------------------------ #
    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for winner in winners:
                if id(winner) not in seen:
                    seen.add(id(winner))
                    unique.append(winner)
        return unique

    @staticmethod
    def _header_line():
        return "{:<5} {:<12} {:<12} {:<6} {:>8} {:>8}".format(
            "No.", "Name", "Emp ID", "Dept", "Points", "Tenure")

    @staticmethod
    def _row_line(index, employee):
        return "{:<5} {:<12} {:<12} {:<6} {:>8} {:>8}".format(
            index,
            employee["name"],
            employee["employee_id"],
            get_department(employee),
            employee["score"],
            employee["tenure"],
        )

    def _render_results(self, colored):
        if not self.results:
            return "No draw results available."
        lines = []
        for position, (prize_name, winners) in enumerate(self.results.items()):
            if position < len(self.PRIZE_COLORS):
                color = self.PRIZE_COLORS[position] if colored else ""
                reset = self.RESET if colored else ""
            else:
                color = ""
                reset = ""
            title_label = (
                self.ORDINAL_NAMES[position]
                if position < len(self.ORDINAL_NAMES) else "Other Prize"
            )
            lines.append(f"{color}=== {title_label}: {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append("  (no winners)")
            else:
                lines.append(self._header_line())
                for index, winner in enumerate(winners, start=1):
                    lines.append(f"{color}{self._row_line(index, winner)}{reset}")
            lines.append("")
        return "\n".join(lines)

    def show_results(self, colored=True):
        print()
        print(self._render_results(colored=colored))

    # ------------------------------------------------------------------ #
    # Fairness evaluation
    # ------------------------------------------------------------------ #
    def evaluate_fairness(self, employees):
        """Compute the Z-test (points), chi-squared test (departments) and the
        automatic randomness marking. Returns a dict."""
        winners = self._unique_winners()
        all_scores = [float(e["score"]) for e in employees]
        result = {
            "winner_count": len(winners),
            "z_statistic": None,
            "z_p_value": None,
            "chi2_statistic": None,
            "chi2_df": None,
            "chi2_p_value": None,
            "min_p_value": None,
            "verdict": "N/A",
            "reasons": [],
        }
        if not winners or not all_scores:
            result["reasons"].append("No winners to evaluate.")
            return result

        # Z-test on participation points
        population_mean = mean(all_scores)
        sigma = sample_stdev(all_scores)
        winner_scores = [float(w["score"]) for w in winners]
        winner_mean = mean(winner_scores)
        n = len(winners)
        if sigma > 0:
            z = (winner_mean - population_mean) / (sigma / math.sqrt(n))
            p_z = two_sided_p_value(z)
        else:
            z = 0.0 if winner_mean == population_mean else float("inf")
            p_z = 1.0 if winner_mean == population_mean else 0.0
        result["population_mean"] = population_mean
        result["winner_mean"] = winner_mean
        result["z_statistic"] = z
        result["z_p_value"] = p_z

        # Chi-squared goodness-of-fit test on department winner counts
        population_counts = Counter(get_department(e) for e in employees)
        winner_counts = Counter(get_department(w) for w in winners)
        total_employees = len(employees)
        chi2 = 0.0
        for dept, emp_count in population_counts.items():
            expected = n * emp_count / total_employees
            observed = winner_counts.get(dept, 0)
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
        df = len(population_counts) - 1
        p_chi2 = chi_square_p_value(chi2, df) if df > 0 else 1.0
        result["chi2_statistic"] = chi2
        result["chi2_df"] = df
        result["chi2_p_value"] = p_chi2

        # Automatic randomness marking
        p_values = [p_z]
        if df > 0:
            p_values.append(p_chi2)
        result["min_p_value"] = min(p_values)

        reasons = []
        if p_z < SIGNIFICANCE_LEVEL:
            reasons.append("Winners' mean points differ significantly from the overall mean (Z-test).")
        if df > 0 and p_chi2 < SIGNIFICANCE_LEVEL:
            reasons.append("Department winner distribution deviates significantly from department proportions (chi-squared test).")
        result["reasons"] = reasons
        result["verdict"] = "PASS" if not reasons else "FAIL"
        return result

    def _fairness_lines(self, employees):
        lines = []
        evaluation = self.evaluate_fairness(employees)

        lines.append("--- Z-test: Mean Participation Points of Winners vs. Overall Mean ---")
        if evaluation["z_statistic"] is None:
            lines.append("No winners to evaluate.")
            lines.append("")
            lines.append("--- Randomness Automatic Marking Function ---")
            lines.append("Randomness mark: N/A (no winners to evaluate)")
            lines.append("")
            return lines

        z = evaluation["z_statistic"]
        z_text = "inf" if math.isinf(z) else f"{z:.4f}"
        lines.append(f"Overall mean points (all employees): {evaluation['population_mean']:.4f}")
        lines.append(f"Mean points of prize winners (n={evaluation['winner_count']}): {evaluation['winner_mean']:.4f}")
        lines.append(f"Z statistic: {z_text}")
        lines.append(f"Two-sided p-value: {evaluation['z_p_value']:.4f}")
        lines.append("Note: sample standard deviation of all employees is used; normal approximation applies.")
        lines.append("")

        lines.append("--- Department Winner Ratios vs. Department Proportions ---")
        winners = self._unique_winners()
        total_employees = len(employees)
        total_winners = len(winners)
        population_counts = Counter(get_department(e) for e in employees)
        winner_counts = Counter(get_department(w) for w in winners)
        lines.append("{:<8} {:>10} {:>14} {:>10} {:>14} {:>12}".format(
            "Dept", "Employees", "Emp. share", "Winners", "Winner share", "Difference"))
        for dept in sorted(population_counts):
            emp_count = population_counts[dept]
            emp_share = emp_count / total_employees
            win_count = winner_counts.get(dept, 0)
            win_share = (win_count / total_winners) if total_winners else 0.0
            diff = win_share - emp_share
            lines.append("{:<8} {:>10} {:>13.2f}% {:>10} {:>13.2f}% {:>+11.2f}pp".format(
                dept, emp_count, emp_share * 100, win_count, win_share * 100, diff * 100))
        lines.append("")
        lines.append("--- Chi-squared Test (Department Distribution) ---")
        lines.append(f"Chi-squared statistic: {evaluation['chi2_statistic']:.4f}")
        lines.append(f"Degrees of freedom: {evaluation['chi2_df']}")
        lines.append(f"Chi-squared test p-value: {evaluation['chi2_p_value']:.4f}")
        lines.append("")

        lines.append("--- Randomness Automatic Marking Function ---")
        mark = evaluation["verdict"]
        if mark == "PASS":
            meaning = "statistically random at the 0.05 significance level"
        else:
            meaning = "not statistically random at the 0.05 significance level"
        lines.append(f"Randomness mark: {mark} ({meaning})")
        lines.append(f"Minimum p-value: {evaluation['min_p_value']:.4f}")
        for reason in evaluation["reasons"]:
            lines.append(f"  - {reason}")
        lines.append("")
        return lines

    def _fairness_section(self, employees):
        header = ["=== Fairness Report ==="]
        return "\n".join(header + self._fairness_lines(employees))

    def display_fairness_report(self, employees):
        print()
        print(self._fairness_section(employees))
        print()

    # ------------------------------------------------------------------ #
    # File output
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=== Draw Results ===",
            self._render_results(colored=False),
            self._fairness_section(employees),
            "",
        ]
        return "\n".join(lines)

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self.file_utils.build_output_path(self.REPORT_PREFIX)
        self.file_utils.write_text(path, content)
        return os.path.abspath(path)
