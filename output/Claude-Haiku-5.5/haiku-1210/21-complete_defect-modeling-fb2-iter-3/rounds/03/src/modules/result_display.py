"""Draw result presentation, fairness report generation and TXT export."""

from datetime import datetime

from modules.employee_list import department_code
from modules.fairness_analyzer import FairnessAnalyzer, SIGNIFICANCE_LEVEL
from utils.console import format_table
from utils.file_utils import FileUtils

RESET = "\033[0m"
# Colours are assigned by prize order: first prize red, second blue, third green.
PRIZE_COLORS = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}
RESULT_HEADERS = ["Index", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]
RESULT_FILE_PREFIX = "lottery_result"


class ResultDisplay:
    """Displays draw results and the fairness report."""

    def __init__(self):
        self.results = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()

    def set_results(self, results):
        self.results = dict(results) if results else {}

    def display_results(self):
        """Print winners grouped by prize with colours (terminal output)."""
        if not self.results:
            print("No draw results available.")
            return
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS.get(index, "")
            reset = RESET if color else ""
            print(f"{color}{self._group_text(prize_name, winners)}{reset}")

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full TXT report: draw results plus fairness report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Result",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Employees in list: {len(employees) if employees else 0}",
            "",
            "==== Draw Results ====",
        ]
        lines.extend(self._result_lines())
        lines.append("==== Fairness Report ====")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as lottery_result_YYYYMMDD_HHMMSS.txt in the current directory and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.timestamped_path(RESULT_FILE_PREFIX, "txt", directory="")
        self._file_utils.write_text(path, content)
        return path

    def _group_text(self, prize_name, winners):
        header = f"=== {prize_name} ({len(winners)} winner(s)) ==="
        if not winners:
            return f"{header}\nNo winners drawn (insufficient candidates)."
        rows = [
            [
                index,
                winner["name"],
                winner["employee_id"],
                department_code(winner["employee_id"]),
                winner["score"],
                winner["tenure"],
            ]
            for index, winner in enumerate(winners, start=1)
        ]
        return f"{header}\n{format_table(RESULT_HEADERS, rows)}"

    def _result_lines(self):
        if not self.results:
            return ["No draw results available.", ""]
        lines = []
        for prize_name, winners in self.results.items():
            lines.append(self._group_text(prize_name, winners))
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        analysis = self._analyzer.analyze(employees or [], self.results)
        if analysis is None:
            return ["Fairness report unavailable: no winners drawn or employee list empty."]

        p_value = analysis["p_value"]
        if p_value < SIGNIFICANCE_LEVEL:
            conclusion = "Winners' mean points differ significantly from the overall mean (p < 0.05)."
        else:
            conclusion = "No significant difference between winners' mean points and the overall mean (p >= 0.05)."

        chi2_p = analysis["chi2_p_value"]
        if chi2_p < SIGNIFICANCE_LEVEL:
            chi2_conclusion = "Department winner ratios differ significantly from department proportions (p < 0.05)."
        else:
            chi2_conclusion = "No significant difference between department winner ratios and department proportions (p >= 0.05)."

        lines = [
            "== Fairness Report ==",
            f"Unique winners: {analysis['winner_count']}",
            f"Winners' mean participation points: {analysis['winner_mean_points']:.4f}",
            f"Overall mean participation points: {analysis['overall_mean_points']:.4f}",
            f"Z-score: {analysis['z_score']:.4f}",
            f"P-value (two-sided Z-test): {p_value:.4f}",
            f"Conclusion: {conclusion}",
            "",
            f"Chi-squared statistic: {analysis['chi2_statistic']:.4f}",
            f"Degrees of freedom: {analysis['chi2_df']}",
            f"P-value (chi-squared test): {chi2_p:.4f}",
            f"Conclusion: {chi2_conclusion}",
            "",
            "Department winner ratios vs. department proportions:",
        ]
        rows = [
            [
                dept["code"],
                dept["headcount"],
                f"{dept['department_proportion'] * 100:.2f}%",
                dept["winner_count"],
                f"{dept['winner_ratio'] * 100:.2f}%",
            ]
            for dept in analysis["departments"]
        ]
        lines.append(format_table(
            ["Department", "Headcount", "Proportion", "Winners", "Winner Ratio"],
            rows,
        ))
        return lines
