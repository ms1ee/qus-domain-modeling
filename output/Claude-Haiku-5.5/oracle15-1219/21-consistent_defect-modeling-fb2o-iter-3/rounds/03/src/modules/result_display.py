"""Result visualization, fairness report generation and TXT export."""

from datetime import datetime

from modules.fairness_analyzer import FairnessAnalyzer
from utils.file_utils import FileUtils


RESET = "\033[0m"
RED = "\033[31m"
BLUE = "\033[34m"
GREEN = "\033[32m"


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self):
        self.results = {}
        self.analyzer = FairnessAnalyzer()
        self.file_utils = FileUtils()

    def set_results(self, results):
        self.results = dict(results) if results else {}

    def display_results(self):
        """Print draw results grouped by prize with colors."""
        if not self.results:
            print("No draw results available.")
            return
        for line in self._result_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        if not self.results:
            print("No draw results available.")
            return
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full text content of the TXT result file."""
        lines = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY RESULTS",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save results and fairness report to a TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self.file_utils.build_result_path()
        self.file_utils.write_text(path, content)
        return path

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _wrap(text, color):
        return f"{color}{text}{RESET}" if color else text

    @staticmethod
    def _color_for(prize_name):
        lowered = prize_name.lower()
        if "first" in lowered or "一等" in prize_name:
            return RED
        if "second" in lowered or "二等" in prize_name:
            return BLUE
        if "third" in lowered or "三等" in prize_name:
            return GREEN
        return ""

    def _result_lines(self, colored):
        lines = ["=" * 70, "DRAW RESULTS", "=" * 70]
        for prize_name, winners in self.results.items():
            color = self._color_for(prize_name) if colored else ""
            header = f"== {prize_name} ({len(winners)} winner(s)) =="
            lines.append(self._wrap(header, color))
            if not winners:
                lines.append("  No winners drawn for this prize.")
            else:
                lines.append(
                    f"  {'No.':<5}{'Name':<14}{'Employee ID':<14}"
                    f"{'Dept':<8}{'Points':<8}{'Tenure(m)':<10}"
                )
                for index, winner in enumerate(winners, start=1):
                    row = (
                        f"  {index:<5}{winner['name']:<14}{winner['employee_id']:<14}"
                        f"{FairnessAnalyzer.department_code(winner['employee_id']):<8}"
                        f"{winner['score']:<8}{winner['tenure']:<10}"
                    )
                    lines.append(self._wrap(row, color))
            lines.append("")
        return lines

    def _verdict(self, p_value):
        if p_value > self.SIGNIFICANCE_LEVEL:
            return "Statistically consistent with randomness"
        return "Not statistically consistent with randomness (p <= 0.05)"

    def _fairness_lines(self, employees):
        analysis = self.analyzer.analyze(employees, self.results)
        lines = [
            "=" * 70,
            "FAIRNESS REPORT",
            "=" * 70,
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {analysis['total_employees']}",
            f"Total winners: {analysis['winner_count']}",
        ]
        if analysis["winner_count"] == 0:
            lines.append("No winners to analyze.")
            return lines

        lines.append("")
        lines.append("[1] Z-test: mean participation points of winners vs. overall mean")
        lines.append(f"  Mean points (winners): {analysis['mean_winners']:.4f}")
        lines.append(f"  Mean points (overall): {analysis['mean_overall']:.4f}")
        lines.append(f"  Z statistic: {analysis['z_statistic']:.4f}")
        lines.append(f"  p-value: {analysis['z_p_value']:.4f}")
        lines.append(f"  Conclusion: {self._verdict(analysis['z_p_value'])}")

        lines.append("")
        lines.append("[2] Chi-square test: department winner ratios vs. department proportions")
        for row in analysis["department_rows"]:
            lines.append(
                f"  Dept {row['code']}: population ratio {row['population_ratio'] * 100:.2f}%, "
                f"expected winners {row['expected']:.2f}, observed winners {row['winners']} "
                f"(winner ratio {row['winner_ratio'] * 100:.2f}%)"
            )
        lines.append(f"  Chi-square value (χ²): {analysis['chi_square']:.4f}")
        lines.append(f"  Degrees of freedom: {analysis['chi_df']}")
        lines.append(f"  p-value: {analysis['chi_p_value']:.4f}")
        lines.append(f"  Conclusion: {self._verdict(analysis['chi_p_value'])}")

        lines.append("")
        overall_consistent = (
            analysis["z_p_value"] > self.SIGNIFICANCE_LEVEL
            and analysis["chi_p_value"] > self.SIGNIFICANCE_LEVEL
        )
        overall = (
            "Statistically consistent with randomness"
            if overall_consistent
            else "Not statistically consistent with randomness"
        )
        lines.append(f"Overall conclusion: {overall}")
        return lines
