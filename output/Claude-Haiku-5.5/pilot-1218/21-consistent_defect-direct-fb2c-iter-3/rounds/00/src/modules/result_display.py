"""Result presentation, fairness analysis and report generation."""

import datetime
import os
import statistics
from collections import Counter

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_sf, normal_two_sided_p


class ResultDisplay:
    """Displays lottery results and fairness reports."""

    COLOR_RESET = "\033[0m"
    PRIZE_COLORS = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}  # red, blue, green
    SIGNIFICANCE_LEVEL = 0.05
    CONSISTENT_TEXT = "Statistically consistent with randomness"
    INCONSISTENT_TEXT = "Statistically inconsistent with randomness (p <= 0.05)"

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = {name: list(group) for name, group in results.items()}

    def display_results(self) -> None:
        """Print winners grouped by prize with colors."""
        print("\n".join(self._result_lines(use_color=True)))

    def display_fairness_report(self, employees) -> None:
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees) -> str:
        """Text of the TXT report: results and fairness report."""
        now = datetime.datetime.now()
        lines = [
            "LOTTERY RESULTS REPORT",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt; return its path."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.generate_report_filename()
        return self._file_utils.write_text(os.path.join(os.getcwd(), filename), content)

    # ----- results -----

    @staticmethod
    def _department(employee_id) -> str:
        return str(employee_id)[:2]

    def _result_lines(self, use_color: bool) -> list:
        if not self._results:
            return ["No draw results available."]
        lines = []
        for position, (prize_name, group) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS.get(position, "") if use_color else ""
            reset = self.COLOR_RESET if color else ""
            lines.append(f"{color}=== {prize_name} ({len(group)} winner(s)) ==={reset}")
            if not group:
                lines.append(f"{color}  (no winners drawn){reset}")
            for index, employee in enumerate(group, start=1):
                lines.append(
                    f"{color}  {index:>3}. Name: {employee['name']} | "
                    f"ID: {employee['employee_id']} | "
                    f"Dept: {self._department(employee['employee_id'])} | "
                    f"Points: {employee['score']} | "
                    f"Tenure: {employee['tenure']} months{reset}"
                )
        return lines

    # ----- fairness -----

    def _compute_fairness(self, employees) -> dict:
        winners = [w for group in self._results.values() for w in group]
        stats = {
            "winner_count": len(winners),
            "overall_mean": None,
            "winner_mean": None,
            "std": None,
            "z": None,
            "z_p": None,
            "dept_rows": [],
            "chi2": None,
            "chi_df": None,
            "chi_p": None,
        }
        if not employees:
            return stats

        scores = [float(e["score"]) for e in employees]
        overall_mean = sum(scores) / len(scores)
        std = statistics.pstdev(scores)
        stats["overall_mean"] = overall_mean
        stats["std"] = std

        if winners:
            winner_scores = [float(w["score"]) for w in winners]
            winner_mean = sum(winner_scores) / len(winner_scores)
            stats["winner_mean"] = winner_mean
            if std > 0:
                n = len(winners)
                z = (winner_mean - overall_mean) / (std / (n ** 0.5))
                stats["z"] = z
                stats["z_p"] = normal_two_sided_p(z)

        total_employees = len(employees)
        dept_totals = Counter(self._department(e["employee_id"]) for e in employees)
        dept_observed = Counter(self._department(w["employee_id"]) for w in winners)
        dept_rows = []
        for dept in sorted(dept_totals):
            share = dept_totals[dept] / total_employees
            expected = len(winners) * share
            observed = dept_observed.get(dept, 0)
            dept_rows.append((dept, dept_totals[dept], share, expected, observed))
        stats["dept_rows"] = dept_rows

        if winners and len(dept_totals) > 1:
            chi2 = 0.0
            for _, _, _, expected, observed in dept_rows:
                if expected > 0:
                    chi2 += (observed - expected) ** 2 / expected
            df = len(dept_totals) - 1
            stats["chi2"] = chi2
            stats["chi_df"] = df
            stats["chi_p"] = chi_square_sf(chi2, df)
        return stats

    def _conclusion(self, p_value: float) -> str:
        return self.CONSISTENT_TEXT if p_value > self.SIGNIFICANCE_LEVEL else self.INCONSISTENT_TEXT

    def _fairness_lines(self, employees) -> list:
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return lines

        stats = self._compute_fairness(employees)
        if stats["winner_count"] == 0:
            lines.append("No winners to evaluate.")
            return lines

        lines.append("Test 1: Z-test on participation points (winners vs. overall)")
        lines.append(f"  Overall mean points : {stats['overall_mean']:.4f}")
        lines.append(
            f"  Winners mean points : {stats['winner_mean']:.4f} (n = {stats['winner_count']})"
        )
        lines.append(f"  Population std dev  : {stats['std']:.4f}")
        if stats["z"] is None:
            lines.append("  Not applicable: no variation in participation points.")
        else:
            lines.append(f"  Z = {stats['z']:.4f}, p-value = {stats['z_p']:.4f}")
            lines.append(f"  Conclusion: {self._conclusion(stats['z_p'])}")

        lines.append("")
        lines.append("Test 2: Chi-square test on department distribution")
        lines.append(
            f"  {'Dept':<6}{'Employees':>10}{'Share':>10}{'Expected':>12}{'Observed':>10}"
        )
        for dept, count, share, expected, observed in stats["dept_rows"]:
            lines.append(
                f"  {dept:<6}{count:>10}{share * 100:>9.2f}%{expected:>12.2f}{observed:>10}"
            )
        if stats["chi2"] is None:
            lines.append("  Not applicable: fewer than two departments or no winners.")
        else:
            lines.append(
                f"  chi2 = {stats['chi2']:.4f}, df = {stats['chi_df']}, "
                f"p-value = {stats['chi_p']:.4f}"
            )
            lines.append(f"  Conclusion: {self._conclusion(stats['chi_p'])}")
        return lines
