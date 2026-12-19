"""Result presentation, fairness report and report export."""

from collections import Counter
import statistics

from utils.file_utils import FileUtils
from modules.statistics_tests import (
    SIGNIFICANCE_LEVEL,
    z_test_mean,
    chi_square_goodness_of_fit,
)

# ANSI colors by prize order: first red, second blue, third green, others default.
PRIZE_COLORS = ("31", "34", "32")
RESET_CODE = "\033[0m"
CONSISTENT_TEXT = "Statistically consistent with randomness"
DEVIATION_TEXT = "Deviation from randomness detected (p <= 0.05)"

RESULT_HEADERS = ["No.", "Name", "Employee ID", "Department", "Points", "Tenure(months)"]


def department_of(employee_id):
    return employee_id[:2]


class ResultDisplay:
    """Displays draw results and generates the fairness report."""

    def __init__(self, file_utils=None, output_func=print):
        self.file_utils = file_utils or FileUtils()
        self._print = output_func
        self.results = {}

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def set_results(self, results):
        self.results = {name: [dict(w) for w in winners]
                        for name, winners in results.items()}

    def _winners(self):
        return [w for winners in self.results.values() for w in winners]

    @staticmethod
    def _colorize(text, index, colorize):
        if not colorize or index >= len(PRIZE_COLORS):
            return text
        return f"\033[{PRIZE_COLORS[index]}m{text}{RESET_CODE}"

    def render_results(self, colorize=False):
        if not self.results:
            return "No lottery results available."
        lines = []
        for index, (prize_name, winners) in enumerate(self.results.items()):
            lines.append(self._colorize(
                f"=== {prize_name} ({len(winners)} winner(s)) ===", index, colorize))
            if not winners:
                lines.append("  (No winners drawn)")
                lines.append("")
                continue
            rows = []
            for i, w in enumerate(winners, 1):
                rows.append([i, w["name"], w["employee_id"],
                             department_of(w["employee_id"]),
                             w["score"], w["tenure"]])
            table_lines = FileUtils.format_table(RESULT_HEADERS, rows).splitlines()
            lines.extend(self._colorize(line, index, colorize) for line in table_lines)
            lines.append("")
        return "\n".join(lines)

    def display_results(self):
        self._print(self.render_results(colorize=True))

    # ------------------------------------------------------------------ #
    # Fairness report
    # ------------------------------------------------------------------ #
    def render_fairness_report(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return "\n".join(lines)

        winners = self._winners()
        lines.append(f"Total population: {len(employees)}")
        lines.append(f"Total winner entries: {len(winners)}")
        if not winners:
            lines.append("No winners drawn; fairness tests are not applicable.")
            return "\n".join(lines)

        # 1. Z-test on participation points
        lines.append("")
        lines.append("1. Z-test: participation points of winners vs overall mean")
        z_result = z_test_mean(
            [w["score"] for w in winners],
            [e["score"] for e in employees])
        if z_result is None:
            lines.append("   Not computable (zero variance in population).")
        else:
            z_value, p_value = z_result
            lines.append(f"   Winners mean points : {statistics.fmean([w['score'] for w in winners]):.4f}")
            lines.append(f"   Overall mean points : {statistics.fmean([e['score'] for e in employees]):.4f}")
            lines.append(f"   z = {z_value:.4f}, p-value = {p_value:.4f}")
            conclusion = CONSISTENT_TEXT if p_value > SIGNIFICANCE_LEVEL else DEVIATION_TEXT
            lines.append(f"   Conclusion: {conclusion}")

        # 2. Chi-square test on department ratios
        lines.append("")
        lines.append("2. Chi-square test: department winner ratios vs department proportions")
        population_counts = Counter(department_of(e["employee_id"]) for e in employees)
        winner_counts = Counter(department_of(w["employee_id"]) for w in winners)
        total_population = len(employees)
        total_winners = len(winners)
        expected = {}
        lines.append(f"   {'Dept':<6}{'Population':>12}{'Pop.share':>12}"
                     f"{'Winners':>10}{'Win.ratio':>12}{'Expected':>12}")
        for dept in sorted(population_counts):
            share = population_counts[dept] / total_population
            exp_count = total_winners * share
            expected[dept] = exp_count
            obs = winner_counts.get(dept, 0)
            ratio = obs / total_winners
            lines.append(f"   {dept:<6}{population_counts[dept]:>12}{share * 100:>11.2f}%"
                         f"{obs:>10}{ratio * 100:>11.2f}%{exp_count:>12.2f}")

        chi_result = chi_square_goodness_of_fit(dict(winner_counts), expected)
        chi2, df, p_value = chi_result
        lines.append(f"   chi2 = {chi2:.4f}, df = {df}, p-value = {p_value:.4f}")
        conclusion = CONSISTENT_TEXT if p_value > SIGNIFICANCE_LEVEL else DEVIATION_TEXT
        lines.append(f"   Conclusion: {conclusion}")

        return "\n".join(lines)

    def display_fairness_report(self, employees):
        self._print(self.render_fairness_report(employees))

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        header = [
            "Cheng Qingdao District 1 Lottery Results",
            "=" * 50,
            "",
        ]
        body = [
            self.render_results(colorize=False),
            "",
            self.render_fairness_report(employees),
            "",
        ]
        return "\n".join(header + body)

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        filename = FileUtils.build_result_filename()
        return self.file_utils.save_text(content, filename)
