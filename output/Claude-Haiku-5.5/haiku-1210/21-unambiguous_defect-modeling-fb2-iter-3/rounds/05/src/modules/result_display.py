"""Presentation of draw results, fairness verification and TXT report generation."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from modules.employee_list import department_of, format_employee_table
from utils.file_utils import FileUtils
from utils.stats_utils import chi_squared_goodness_of_fit, mean, population_std, z_test_one_sample

SIGNIFICANCE_LEVEL = 0.05
NUMBER_OF_FAIRNESS_TESTS = 2
# Bonferroni correction: the two fairness tests share the overall 5% error budget,
# so a fair draw is marked unreasonable only with strong evidence.
ADJUSTED_SIGNIFICANCE_LEVEL = SIGNIFICANCE_LEVEL / NUMBER_OF_FAIRNESS_TESTS
RESET_COLOR = "\033[0m"
# Colours by prize position: first prize red, second blue, third green, others default.
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")
REPORT_PREFIX = "lottery_results"


@dataclass
class StatisticalTest:
    test_name: str
    statistic: float
    p_value: float
    conclusion: str


@dataclass
class DepartmentRow:
    code: str
    headcount: int
    proportion: float
    expected_winners: float
    observed_winners: int


@dataclass
class FairnessReport:
    generated_at: datetime
    winners_mean_points: float
    overall_mean_points: float
    is_reasonable: bool
    tests: list = field(default_factory=list)
    departments: list = field(default_factory=list)
    total_winner_slots: int = 0
    verdict: str = ""


class ResultDisplay:
    """Displays lottery results and fairness reports and saves them as TXT files."""

    Z_TEST_NAME = "Z-test (two-sided, mean participation points of winners vs. overall mean)"
    CHI_SQUARED_TEST_NAME = "Chi-squared test (goodness-of-fit: department winner ratio vs. headcount proportion)"

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results: dict of prize name -> list of winning employees (ordered)."""
        if not results:
            self._results = {}
            return
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return any(self._results.values())

    def _all_winners(self):
        return [winner for winners in self._results.values() for winner in winners]

    # ------------------------------------------------------------------
    # Results
    # ------------------------------------------------------------------
    def _results_lines(self, use_color):
        lines = []
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if use_color and index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if winners:
                for row in format_employee_table(winners).splitlines():
                    lines.append(f"{color}{row}{reset}")
            else:
                lines.append("  No winners (draw terminated or insufficient candidates).")
            lines.append("")
        return lines

    def display_results(self):
        """Print the draw results grouped by prize with per-prize colours."""
        if not self._results:
            print("No draw results available.")
            return
        print("\n".join(self._results_lines(use_color=True)))

    # ------------------------------------------------------------------
    # Fairness
    # ------------------------------------------------------------------
    @staticmethod
    def _conclusion(p_value):
        if p_value >= ADJUSTED_SIGNIFICANCE_LEVEL:
            return "No significant deviation (consistent with a fair draw)"
        return "Significant deviation (review recommended)"

    def build_fairness_report(self, employees):
        """Compute the fairness report for the current draw results."""
        if not employees:
            raise ValueError("Employee list is empty.")
        overall_points = [e["score"] for e in employees]
        overall_mean = mean(overall_points)
        overall_sigma = population_std(overall_points)
        generated_at = datetime.now()
        winners = self._all_winners()

        if not winners:
            return FairnessReport(
                generated_at=generated_at,
                winners_mean_points=0.0,
                overall_mean_points=overall_mean,
                is_reasonable=False,
                verdict="Unreasonable - no winners to evaluate.",
            )

        winner_points = [w["score"] for w in winners]
        winners_mean = mean(winner_points)
        tests = []

        # Test 1: two-sided Z-test of winners' mean points against the overall mean.
        z_stat, p_points = z_test_one_sample(winner_points, overall_mean, overall_sigma)
        tests.append(
            StatisticalTest(
                test_name=self.Z_TEST_NAME,
                statistic=z_stat,
                p_value=p_points,
                conclusion=self._conclusion(p_points),
            )
        )

        # Test 2: chi-squared goodness-of-fit of department winner counts vs. proportions.
        headcounts = Counter(department_of(e) for e in employees)
        observed_counts = Counter(department_of(w) for w in winners)
        total_employees = len(employees)
        total_winners = len(winners)
        departments = []
        for code in sorted(set(headcounts) | set(observed_counts)):
            headcount = headcounts.get(code, 0)
            proportion = headcount / total_employees
            departments.append(
                DepartmentRow(
                    code=code,
                    headcount=headcount,
                    proportion=proportion,
                    expected_winners=total_winners * proportion,
                    observed_winners=observed_counts.get(code, 0),
                )
            )
        chi2, _df, p_dept = chi_squared_goodness_of_fit(
            [row.observed_winners for row in departments],
            [row.expected_winners for row in departments],
        )
        tests.append(
            StatisticalTest(
                test_name=self.CHI_SQUARED_TEST_NAME,
                statistic=chi2,
                p_value=p_dept,
                conclusion=self._conclusion(p_dept),
            )
        )

        is_reasonable = all(test.p_value >= ADJUSTED_SIGNIFICANCE_LEVEL for test in tests)
        if is_reasonable:
            verdict = "Reasonable - no statistically significant unfairness detected."
        else:
            verdict = "Unreasonable - statistically significant deviation detected; check weighting rules and draw records."

        return FairnessReport(
            generated_at=generated_at,
            winners_mean_points=winners_mean,
            overall_mean_points=overall_mean,
            is_reasonable=is_reasonable,
            tests=tests,
            departments=departments,
            total_winner_slots=total_winners,
            verdict=verdict,
        )

    @staticmethod
    def _render_fairness_lines(report):
        lines = ["=== Fairness Report ===", f"Generated at: {report.generated_at:%Y-%m-%d %H:%M:%S}"]
        lines.append(f"Number of winner slots: {report.total_winner_slots}")
        if report.total_winner_slots == 0:
            lines.append(f"Result: {report.verdict}")
            return lines
        lines.append(f"Mean participation points of winners: {report.winners_mean_points:.2f}")
        lines.append(f"Overall mean participation points: {report.overall_mean_points:.2f}")
        lines.append(
            f"Difference (winners - overall): {report.winners_mean_points - report.overall_mean_points:+.2f}"
        )
        lines.append("")
        lines.append(
            f"Statistical tests (significance level {SIGNIFICANCE_LEVEL:.2f}, "
            f"Bonferroni-adjusted to {ADJUSTED_SIGNIFICANCE_LEVEL:.3f}):"
        )
        for test in report.tests:
            lines.append(f"  Test: {test.test_name}")
            lines.append(f"    Statistic: {test.statistic:.4f}")
            lines.append(f"    p-value: {test.p_value:.4f}")
            lines.append(f"    Conclusion: {test.conclusion}")
        lines.append("")
        lines.append("Department comparison (winner ratio vs. headcount proportion):")
        lines.append(
            f"  {'Dept':<6}{'Headcount':>10}{'Proportion':>12}{'Expected':>10}"
            f"{'Observed':>10}{'Observed %':>12}"
        )
        for row in report.departments:
            observed_pct = row.observed_winners / report.total_winner_slots
            lines.append(
                f"  {row.code:<6}{row.headcount:>10}{row.proportion:>12.2%}"
                f"{row.expected_winners:>10.2f}{row.observed_winners:>10}{observed_pct:>12.2%}"
            )
        lines.append("")
        lines.append(
            "Note: points- or tenure-based weighting is designed to favour higher values; "
            "a significant deviation may be expected under those rules."
        )
        lines.append(f"Result: {report.verdict}")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        if not self.has_results():
            print("No draw results available. Run the lottery first.")
            return
        report = self.build_fairness_report(employees)
        print("\n".join(self._render_fairness_lines(report)))

    # ------------------------------------------------------------------
    # Report file
    # ------------------------------------------------------------------
    def generate_report_content(self, employees):
        """Return the text content of the TXT report (results and fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        if self.has_results():
            lines.append("--- Draw Results ---")
            lines.extend(self._results_lines(use_color=False))
            if employees:
                lines.append("--- Fairness Report ---")
                lines.extend(self._render_fairness_lines(self.build_fairness_report(employees)))
        else:
            lines.append("No draw results available.")
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path(REPORT_PREFIX, "txt")
        self._file_utils.write_text(path, content)
        return path
