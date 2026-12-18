"""Result presentation, fairness report generation and TXT export."""

from collections import Counter
from datetime import datetime
import math

from utils.console import colorize
from utils.file_utils import FileUtils
from utils.stats import chi_square_test, z_test_sample_mean

PRIZE_COLORS = ("red", "blue", "green")
SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Not statistically consistent with randomness (p <= 0.05)"


def _department(employee):
    return str(employee["employee_id"])[:2]


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    def __init__(self, file_utils=None):
        self._results = {}
        self._file_utils = file_utils or FileUtils()

    def set_results(self, results):
        self._results = {
            name: list(winners) for name, winners in (results or {}).items()
        }

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("No draw results available.")
            return
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else None
            print(colorize(f"=== {prize_name} ===", color))
            if not winners:
                print(colorize("  (no winners)", color))
                continue
            for row_index, winner in enumerate(winners, start=1):
                print(colorize(_format_winner_row(row_index, winner), color))
            print()

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        if not self._results:
            lines.append("No draw results available.")
        for prize_name, winners in self._results.items():
            lines.append(f"[{prize_name}]")
            if not winners:
                lines.append("  (no winners)")
            for row_index, winner in enumerate(winners, start=1):
                lines.append(_format_winner_row(row_index, winner))
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._file_utils.build_result_path()
        return self._file_utils.write_text(path, content)

    def _all_winners(self):
        winners = []
        for prize_winners in self._results.values():
            winners.extend(prize_winners)
        return winners

    def _fairness_lines(self, employees):
        lines = ["=" * 60, "Fairness Report", "=" * 60]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._all_winners()
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Total winning entries: {len(winners)}")
        if not winners:
            lines.append("No winners recorded; fairness tests cannot be performed.")
            return lines

        # Z-test: mean participation points of winners vs overall mean.
        scores = [float(e["score"]) for e in employees]
        population_mean = sum(scores) / len(scores)
        variance = sum((s - population_mean) ** 2 for s in scores) / len(scores)
        population_std = math.sqrt(variance)
        winner_scores = [float(w["score"]) for w in winners]
        winner_mean = sum(winner_scores) / len(winner_scores)
        z_value, z_p = z_test_sample_mean(
            winner_mean, len(winner_scores), population_mean, population_std
        )

        lines.append("")
        lines.append("--- Z-test: Participation Points of Winners vs Overall ---")
        lines.append(f"Overall mean points:  {population_mean:.4f}")
        lines.append(f"Winners mean points:  {winner_mean:.4f}")
        lines.append(f"Z value: {z_value:.4f}")
        lines.append(f"p-value: {z_p:.4f}")
        lines.append(f"Conclusion: {_verdict(z_p)}")

        # Chi-square: department-wise winner ratios vs department proportions.
        population_counts = Counter(_department(e) for e in employees)
        winner_counts = Counter(_department(w) for w in winners)
        total_population = len(employees)
        total_winners = len(winners)
        departments = sorted(population_counts)

        observed = [winner_counts.get(d, 0) for d in departments]
        expected = [total_winners * population_counts[d] / total_population for d in departments]

        lines.append("")
        lines.append("--- Chi-square Test: Department Winner Ratios vs Proportions ---")
        for dept, obs, exp in zip(departments, observed, expected):
            winner_ratio = obs / total_winners * 100
            population_ratio = population_counts[dept] / total_population * 100
            lines.append(
                f"  Dept {dept}: winners {obs} ({winner_ratio:.2f}%) "
                f"vs proportion {population_ratio:.2f}% (expected {exp:.2f})"
            )

        if len(departments) < 2:
            lines.append("Only one department present; chi-square test is not applicable.")
        else:
            chi2, df, chi_p = chi_square_test(observed, expected)
            lines.append(f"Chi-square value (χ²): {chi2:.4f}")
            lines.append(f"Degrees of freedom: {df}")
            lines.append(f"p-value: {chi_p:.4f}")
            lines.append(f"Conclusion: {_verdict(chi_p)}")

        return lines


def _verdict(p_value):
    return CONSISTENT_TEXT if p_value > SIGNIFICANCE_LEVEL else INCONSISTENT_TEXT


def _format_winner_row(index, winner):
    return (
        f"{index:>3}. Name: {winner['name']} | ID: {winner['employee_id']} | "
        f"Dept: {_department(winner)} | Points: {winner['score']} | "
        f"Tenure: {winner['tenure']} months"
    )
