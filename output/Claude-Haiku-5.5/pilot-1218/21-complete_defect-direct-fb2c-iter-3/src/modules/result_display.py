"""Result presentation, fairness verification and TXT report generation."""

import math
import statistics
import sys
from datetime import datetime

from modules.employee_manager import department_of
from utils.file_utils import FileUtils


class ResultDisplay:
    RESET = "\033[0m"
    # Colors by prize rank: First (red), Second (blue), Third (green); others default.
    PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")
    SIGNIFICANCE_LEVEL = 0.05
    CONSISTENT_TEXT = "Statistically consistent with randomness"
    NOT_CONSISTENT_TEXT = "Not statistically consistent with randomness"

    def __init__(self):
        self._file_utils = FileUtils()
        self._results = {}

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    # ------------------------------------------------------- result view
    def display_results(self):
        colored = sys.stdout.isatty()
        print(self._results_text(colored=colored))

    def generate_results_content(self):
        """Plain-text content of the draw results (used for TXT saving)."""
        header = f"Lottery Results\nGenerated: {datetime.now():%Y-%m-%d %H:%M:%S}\n"
        return header + "\n" + self._results_text(colored=False)

    def _results_text(self, colored):
        if not self._results:
            return "No lottery results available."
        lines = []
        for rank, (prize_name, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS[rank] if (colored and rank < len(self.PRIZE_COLORS)) else ""
            reset = self.RESET if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append("  (no winners)")
                lines.append("")
                continue
            lines.append(
                f"{'No.':<6}{'Name':<12}{'Employee ID':<14}{'Dept':<8}"
                f"{'Points':<8}{'Tenure(m)':<10}"
            )
            for index, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}{index:<6}{winner['name']:<12}{winner['employee_id']:<14}"
                    f"{department_of(winner['employee_id']):<8}{winner['score']:<8}"
                    f"{winner['tenure']:<10}{reset}"
                )
            lines.append("")
        return "\n".join(lines).rstrip()

    # ------------------------------------------------------- randomness marking
    def randomness_verdict(self, p_value):
        """Mark a test result: p > 0.05 is statistically consistent with randomness."""
        if p_value > self.SIGNIFICANCE_LEVEL:
            return self.CONSISTENT_TEXT
        return self.NOT_CONSISTENT_TEXT

    # ------------------------------------------------------- fairness
    def display_fairness_report(self, employees):
        print(self.generate_report_content(employees))

    def generate_report_content(self, employees):
        employees = list(employees or [])
        winners = self._unique_winners()
        total_employees = len(employees)
        winner_count = len(winners)
        slots = sum(len(v) for v in self._results.values())

        lines = [
            "=" * 60,
            "Lottery Fairness Report",
            f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "=" * 60,
            "",
            "[1] Overall Summary",
            f"  Total employees: {total_employees}",
            f"  Total prize slots drawn: {slots}",
            f"  Unique winners: {winner_count}",
            "",
        ]

        if total_employees == 0:
            lines.append("No employee data available; the fairness report cannot be computed.")
            return "\n".join(lines)

        verdict_p_values = []

        # [2] Z-test on participation points
        population_scores = [emp["score"] for emp in employees]
        mu = statistics.mean(population_scores)
        sigma = statistics.pstdev(population_scores)
        lines.append("[2] Participation Points Z-Test (winners vs. overall)")
        lines.append(f"  Overall mean points: {mu:.4f}")
        lines.append(f"  Overall std dev (population): {sigma:.4f}")
        if winner_count == 0:
            lines.append("  No winners drawn; Z-test is not applicable.")
        else:
            winner_scores = [winner["score"] for winner in winners]
            winner_mean = statistics.mean(winner_scores)
            lines.append(f"  Winners mean points: {winner_mean:.4f}")
            if sigma == 0:
                z_value = 0.0
                p_value = 1.0
                lines.append("  Note: all employees have identical points; the test is not informative.")
            else:
                z_value = (winner_mean - mu) / (sigma / math.sqrt(winner_count))
                p_value = math.erfc(abs(z_value) / math.sqrt(2))  # two-sided p-value
            verdict_p_values.append(p_value)
            lines.append(f"  Z statistic: {z_value:.4f}")
            lines.append(f"  Two-sided p-value: {p_value:.4f}")
            if p_value < self.SIGNIFICANCE_LEVEL:
                conclusion = "Significant difference at alpha=0.05 (winners' mean differs from overall mean)."
            else:
                conclusion = "No significant difference at alpha=0.05 (consistent with random selection)."
            lines.append(f"  Conclusion: {conclusion}")
            lines.append(f"  Marking: {self.randomness_verdict(p_value)}")
        lines.append("")

        # Department statistics
        population_counts = {}
        for emp in employees:
            dept = department_of(emp["employee_id"])
            population_counts[dept] = population_counts.get(dept, 0) + 1
        winner_counts = {}
        for winner in winners:
            dept = department_of(winner["employee_id"])
            winner_counts[dept] = winner_counts.get(dept, 0) + 1

        # [3] Department ratios
        lines.append("[3] Department Winner Ratios vs. Department Proportions")
        lines.append(
            f"  {'Dept':<8}{'Headcount':<12}{'Dept share%':<14}{'Winners':<10}"
            f"{'Winner share%':<16}{'Difference%':<12}"
        )
        for dept in sorted(population_counts):
            pop_share = population_counts[dept] / total_employees * 100
            win_count = winner_counts.get(dept, 0)
            win_share = (win_count / winner_count * 100) if winner_count else 0.0
            lines.append(
                f"  {dept:<8}{population_counts[dept]:<12}{pop_share:<14.2f}{win_count:<10}"
                f"{win_share:<16.2f}{win_share - pop_share:<+12.2f}"
            )
        lines.append("")

        # [4] Chi-squared goodness-of-fit test on department winner counts
        lines.append("[4] Chi-Squared Goodness-of-Fit Test (winners by department)")
        if winner_count == 0:
            lines.append("  No winners drawn; chi-squared test is not applicable.")
        elif len(population_counts) < 2:
            lines.append("  Only one department present; chi-squared test is not applicable (df = 0).")
        else:
            chi_sq = 0.0
            for dept, pop_count in population_counts.items():
                expected = winner_count * pop_count / total_employees
                observed = winner_counts.get(dept, 0)
                if expected > 0:
                    chi_sq += (observed - expected) ** 2 / expected
            df = len(population_counts) - 1
            chi_p = self._chi_squared_sf(chi_sq, df)
            verdict_p_values.append(chi_p)
            lines.append(f"  Chi-squared statistic: {chi_sq:.4f}")
            lines.append(f"  Degrees of freedom: {df}")
            lines.append(f"  p-value: {chi_p:.4f}")
            if chi_p < self.SIGNIFICANCE_LEVEL:
                conclusion = "Significant difference at alpha=0.05 (winner distribution differs from headcount proportions)."
            else:
                conclusion = "No significant difference at alpha=0.05 (winner distribution consistent with headcount proportions)."
            lines.append(f"  Conclusion: {conclusion}")
            lines.append(f"  Marking: {self.randomness_verdict(chi_p)}")
        lines.append("")

        # [5] Overall marking
        lines.append("[5] Overall Randomness Marking")
        if not verdict_p_values:
            lines.append("  No tests could be computed; no marking available.")
        else:
            overall_p = min(verdict_p_values)
            lines.append(f"  Overall: {self.randomness_verdict(overall_p)}")
            lines.append("  (Overall marking uses the smallest p-value of the tests above.)")
        lines.append("")
        lines.append("End of report.")
        return "\n".join(lines)

    # ------------------------------------------------------- statistics helpers
    @staticmethod
    def _chi_squared_sf(x, df):
        """Survival function (upper tail p-value) of the chi-squared distribution."""
        if x <= 0 or df <= 0:
            return 1.0
        return ResultDisplay._gammaincc(df / 2.0, x / 2.0)

    @staticmethod
    def _gammaincc(a, x):
        """Regularized upper incomplete gamma function Q(a, x)."""
        if x <= 0:
            return 1.0
        log_prefix = -x + a * math.log(x) - math.lgamma(a)
        if x < a + 1.0:
            # Series expansion for P(a, x); Q = 1 - P
            term = 1.0 / a
            total = term
            ap = a
            for _ in range(10000):
                ap += 1.0
                term *= x / ap
                total += term
                if abs(term) < abs(total) * 1e-14:
                    break
            p_value = total * math.exp(log_prefix)
            return max(0.0, min(1.0, 1.0 - p_value))
        # Continued fraction (modified Lentz) for Q(a, x)
        tiny = 1e-300
        b = x + 1.0 - a
        c = 1.0 / tiny
        d = 1.0 / b
        h = d
        for i in range(1, 10000):
            an = -i * (i - a)
            b += 2.0
            d = an * d + b
            if abs(d) < tiny:
                d = tiny
            c = b + an / c
            if abs(c) < tiny:
                c = tiny
            d = 1.0 / d
            delta = d * c
            h *= delta
            if abs(delta - 1.0) < 1e-14:
                break
        return max(0.0, min(1.0, math.exp(log_prefix) * h))

    # ------------------------------------------------------- saving
    def save_report(self, employees):
        """Save the fairness report as a TXT file and return its path."""
        path = self._file_utils.build_output_path()
        content = self.generate_report_content(employees)
        return self._file_utils.write_text(path, content)

    def save_results(self):
        """Save the draw results as a TXT file and return its path."""
        path = self._file_utils.build_output_path()
        return self._file_utils.write_text(path, self.generate_results_content())

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique
