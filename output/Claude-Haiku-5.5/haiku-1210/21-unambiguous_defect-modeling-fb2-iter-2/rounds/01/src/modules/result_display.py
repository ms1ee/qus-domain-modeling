"""Result presentation, fairness reporting and TXT export."""

from modules.fairness_analyzer import FairnessAnalyzer
from utils.file_utils import FileUtils
from utils.table_formatter import format_table

RESET = "\033[0m"
PRIZE_COLORS = ("\033[91m", "\033[94m", "\033[92m")  # First: red, Second: blue, Third: green
REPORT_PREFIX = "lottery_result"


class ResultDisplay:
    RESULT_HEADERS = ["No.", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]

    def __init__(self, file_utils=None, analyzer=None, use_color=True):
        self._file_utils = file_utils or FileUtils()
        self._analyzer = analyzer or FairnessAnalyzer()
        self._use_color = use_color
        self._results = {}

    def set_results(self, results):
        """results: {prize name: [employee dicts]} in prize order, as returned by execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self):
        print(self._format_results(color=self._use_color))

    def _format_results(self, color):
        if not self._results:
            return "No draw results available. Run a draw first."
        blocks = ["=== Draw Results ==="]
        for position, (prize_name, winners) in enumerate(self._results.items()):
            code = PRIZE_COLORS[position] if color and position < len(PRIZE_COLORS) else ""
            reset = RESET if code else ""
            blocks.append("")
            blocks.append(f"{code}{prize_name} - {len(winners)} winner(s){reset}")
            if not winners:
                blocks.append("  No winners (draw terminated: not enough eligible candidates).")
                continue
            rows = [
                [index, w["name"], w["employee_id"], w["employee_id"][:2], w["score"], w["tenure"]]
                for index, w in enumerate(winners, start=1)
            ]
            for line in format_table(self.RESULT_HEADERS, rows).splitlines():
                blocks.append(f"{code}{line}{reset}")
        return "\n".join(blocks)

    def _unique_winners(self):
        all_winners = []
        for winners in self._results.values():
            all_winners.extend(winners)
        return FairnessAnalyzer.unique_winners(all_winners)

    def _format_fairness(self, report):
        lines = ["=== Fairness Report ==="]
        lines.append(f"Generated at: {report.generated_at:%Y-%m-%d %H:%M:%S}")
        lines.append(f"Unique winners: {report.total_winners}")
        if report.total_winners == 0:
            lines.append("No winners to evaluate.")
            lines.append("Marking: PASS (no winners to evaluate)" if report.is_reasonable
                         else "Marking: FAIL")
            return "\n".join(lines)

        lines.append(f"Winners' mean participation points: {report.winner_mean_points:.2f}")
        lines.append(f"Overall mean participation points: {report.overall_mean_points:.2f}")
        lines.append(f"Z-test (winners' mean vs overall mean): z = {report.z_statistic:.4f}, "
                     f"p = {report.z_p_value:.4f}")
        lines.append(f"Chi-squared test (department distribution, goodness-of-fit): "
                     f"chi2 = {report.chi_square_statistic:.4f}, df = {report.chi_square_df}, "
                     f"p = {report.chi_square_p_value:.4f}")
        lines.append("Department breakdown:")
        rows = [
            [d.code, d.headcount, f"{d.proportion:.2%}", d.winner_count,
             f"{d.winner_ratio:.2%}", f"{d.expected_winners:.2f}"]
            for d in report.department_statistics
        ]
        lines.append(format_table(
            ["Department", "Headcount", "Proportion", "Winners", "Winner Ratio", "Expected"], rows))
        if report.is_reasonable:
            lines.append("Conclusion: REASONABLE - winner characteristics are consistent with the "
                         "population (significance level 0.05).")
            lines.append(f"Marking: {report.marking} (results look reasonable)")
        else:
            lines.append("Conclusion: NOT REASONABLE - a statistically significant deviation was detected "
                         "(significance level 0.05). Points-based or tenure-based weighting "
                         "intentionally favours some employees, so deviations may be expected.")
            lines.append(f"Marking: {report.marking} (results do not look reasonable)")
        return "\n".join(lines)

    def display_fairness_report(self, employees):
        report = self._analyzer.analyze(employees, self._unique_winners())
        print(self._format_fairness(report))

    def generate_report_content(self, employees):
        report = self._analyzer.analyze(employees, self._unique_winners())
        parts = [
            "Cheng Qingdao District 1 Lottery System - Draw Result Report",
            "Algorithm: A-Res weighted random sampling",
            "",
            self._format_results(color=False),
            "",
            self._format_fairness(report),
        ]
        return "\n".join(parts) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped_text(REPORT_PREFIX, content)
