"""Result visualization, fairness report display and TXT export."""

from datetime import datetime

from modules.fairness_analyzer import FairnessAnalyzer, SIGNIFICANCE_LEVEL
from modules.employee_manager import get_department_code
from utils.console import colorize
from utils.file_utils import FileUtils

POSITION_COLORS = ["red", "blue", "green"]
NAME_KEYWORD_COLORS = [("first", "red"), ("second", "blue"), ("third", "green")]
NAME_CHINESE_COLORS = [("一等", "red"), ("二等", "blue"), ("三等", "green")]
RESULT_FILE_PREFIX = "fairness_report"


class ResultDisplay:
    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.analyzer = FairnessAnalyzer()
        self.results = {}

    def set_results(self, results):
        self.results = dict(results) if results else {}

    # --------------------------------------------------------- draw results
    def display_results(self):
        print("\n".join(self._result_lines(colored=True)))

    def _color_for(self, prize_name, position):
        lowered = prize_name.lower()
        for keyword, color in NAME_KEYWORD_COLORS:
            if keyword in lowered:
                return color
        for keyword, color in NAME_CHINESE_COLORS:
            if keyword in prize_name:
                return color
        if position < len(POSITION_COLORS):
            return POSITION_COLORS[position]
        return "default"

    def _result_lines(self, colored):
        if not self.results:
            return ["No draw results available."]

        lines = []
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = self._color_for(prize_name, position) if colored else "default"
            header = f"=== {prize_name} ({len(winners)} winner(s)) ==="
            lines.append(colorize(header, color))

            if not winners:
                lines.append("  (no winners: draw terminated or not enough candidates)")
            else:
                lines.append(
                    f"  {'No.':<5}{'Name':<14}{'Employee ID':<14}"
                    f"{'Dept':<8}{'Points':<8}{'Tenure(mo)':<12}"
                )
                for index, winner in enumerate(winners, start=1):
                    row = (
                        f"  {index:<5}{winner['name']:<14}{winner['employee_id']:<14}"
                        f"{get_department_code(winner['employee_id']):<8}"
                        f"{winner['score']:<8}{winner['tenure']:<12}"
                    )
                    lines.append(colorize(row, color))
            lines.append("")
        return lines

    # ------------------------------------------------------ fairness report
    def display_fairness_report(self, employees):
        print("\n".join(self._fairness_lines(employees)))

    def _fairness_lines(self, employees):
        report = self.analyzer.analyze(self.results, employees)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {report['total_employees']}",
            f"Total winner entries: {report['winner_count']}",
            "",
            "--- Z-test: winners' mean participation points vs. overall mean ---",
            f"Overall mean participation points: {report['overall_mean']:.2f}",
            f"Winners' mean participation points: {report['winner_mean']:.2f}",
            f"Population std. deviation of points: {report['std_dev']:.2f}",
            f"Z-score: {report['z_score']:.4f}",
            f"Two-sided p-value: {report['p_value']:.4f}",
        ]
        if report["note"]:
            lines.append(f"Note: {report['note']}")

        if report["significant"]:
            lines.append(
                f"Z-test conclusion: winners' mean points differ significantly from the overall mean "
                f"(p < {SIGNIFICANCE_LEVEL})."
            )
        else:
            lines.append(
                f"Z-test conclusion: no significant difference detected at alpha = {SIGNIFICANCE_LEVEL} "
                f"(p >= {SIGNIFICANCE_LEVEL})."
            )

        lines.append("")
        lines.append("--- Chi-squared test: department winners vs. department proportions ---")
        lines.append(f"Chi-squared statistic: {report['chi_square']:.4f}")
        lines.append(f"Degrees of freedom: {report['chi_square_df']}")
        lines.append(f"Chi-squared p-value: {report['chi_square_p_value']:.4f}")
        if report["chi_square_passed"]:
            lines.append(
                f"Chi-squared conclusion: department winner distribution is consistent with "
                f"department proportions (p >= {SIGNIFICANCE_LEVEL})."
            )
        else:
            lines.append(
                f"Chi-squared conclusion: department winner distribution deviates from "
                f"department proportions (p < {SIGNIFICANCE_LEVEL})."
            )

        lines.append("")
        lines.append("--- Department winner ratio vs. department proportion ---")
        lines.append(
            f"  {'Dept':<8}{'Headcount':<12}{'Proportion':<13}{'Winners':<10}{'Winner Ratio':<14}"
        )
        for item in report["department_ratios"]:
            lines.append(
                f"  {item['code']:<8}{item['headcount']:<12}"
                f"{item['department_proportion'] * 100:>10.2f}%  "
                f"{item['winner_count']:<10}"
                f"{item['winner_ratio'] * 100:>11.2f}%"
            )

        lines.append("")
        lines.append(
            f"Randomness verdict: {report['randomness_verdict']} "
            f"({report['randomness_score']}/2 tests passed at alpha = {SIGNIFICANCE_LEVEL})"
        )
        return lines

    # --------------------------------------------------------- report files
    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self.file_utils.build_output_path(RESULT_FILE_PREFIX, "txt")
        return self.file_utils.write_text(path, content)
