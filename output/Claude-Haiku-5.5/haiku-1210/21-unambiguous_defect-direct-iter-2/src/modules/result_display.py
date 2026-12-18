"""Result presentation, fairness report generation and saving."""

from modules.fairness_analyzer import FairnessAnalyzer
from modules.employee_manager import get_department
from utils.console import Console
from utils.file_utils import FileUtils


PRIZE_COLORS = ["red", "blue", "green"]


class ResultDisplay:
    """Displays draw results and fairness reports."""

    def __init__(self, console=None):
        self._console = console or Console()
        self._results = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store the draw results (dict prize name -> list of winners)."""
        self._results = {name: list(group) for name, group in (results or {}).items()}

    def has_results(self):
        """True if draw results are stored."""
        return bool(self._results)

    def display_results(self):
        """Print the draw results grouped by prize with colors."""
        for line in self._result_lines(use_color=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees, use_color=True):
            print(line)

    def generate_report_content(self, employees):
        """Text content of the TXT report (results and fairness report)."""
        lines = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY REPORT",
            "=" * 60,
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees, use_color=False))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_text(content, prefix="lottery_report")

    def _colorize(self, text, color, use_color):
        return self._console.colorize(text, color) if use_color else text

    def _result_lines(self, use_color):
        lines = ["=== DRAW RESULTS ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        header = f"{'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}"
        for idx, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[idx] if idx < len(PRIZE_COLORS) else None
            lines.append(self._colorize(f"[{prize_name}] - {len(winners)} winner(s)", color, use_color))
            if not winners:
                lines.append(self._colorize("  No winners (draw terminated or no candidates).", color, use_color))
                continue
            lines.append(self._colorize(header, color, use_color))
            for pos, emp in enumerate(winners, 1):
                row = (
                    f"{pos:<5}{emp['name']:<14}{emp['employee_id']:<14}"
                    f"{get_department(emp['employee_id']):<6}"
                    f"{emp['score']:>8}{emp['tenure']:>11}"
                )
                lines.append(self._colorize(row, color, use_color))
        return lines

    def _fairness_lines(self, employees, use_color):
        analysis = self._analyzer.analyze(employees, self._results)
        alpha = analysis["alpha"]
        lines = ["=== FAIRNESS REPORT ===", f"Significance level (alpha): {alpha}"]

        points = analysis["points_test"]
        lines.append("")
        lines.append("1. Participation points: winners vs overall mean")
        lines.append("   Test: one-sample t-test (two-sided)")
        lines.append(f"   Overall mean points: {points['overall_mean']:.2f}")
        if points["winner_mean"] is None:
            lines.append("   Winners' mean points: N/A (no winners)")
        else:
            lines.append(f"   Winners' mean points: {points['winner_mean']:.2f} (n = {points['winner_count']})")
        if points["p_value"] is None:
            lines.append("   t-statistic: N/A, p-value: N/A (fewer than 2 winners)")
        else:
            lines.append(f"   t-statistic: {points['t_statistic']:.4f}, p-value: {points['p_value']:.4f}")
            conclusion = (
                "no significant difference" if points["p_value"] >= alpha else "significant difference"
            )
            lines.append(f"   Conclusion: {conclusion}")

        dept_test = analysis["department_test"]
        lines.append("")
        lines.append("2. Department representation: winners vs headcount proportion")
        lines.append("   Test: chi-square goodness-of-fit")
        lines.append(f"   {'Dept':<8}{'Headcount':>10}{'Share':>10}{'Winners':>10}{'Win share':>12}")
        for row in analysis["department_rows"]:
            win_share = "N/A" if row["winner_share"] is None else f"{row['winner_share']:.2%}"
            lines.append(
                f"   {row['department']:<8}{row['headcount']:>10}{row['share']:>10.2%}"
                f"{row['winners']:>10}{win_share:>12}"
            )
        if dept_test["p_value"] is None:
            lines.append("   chi-square: N/A, p-value: N/A (no winners or fewer than 2 departments)")
        else:
            lines.append(
                f"   chi-square: {dept_test['chi_square']:.4f}, df: {dept_test['df']}, "
                f"p-value: {dept_test['p_value']:.4f}"
            )
            if dept_test["low_expected_cells"]:
                lines.append(
                    f"   Note: {dept_test['low_expected_cells']} department(s) have expected count < 5; "
                    "the chi-square approximation is less reliable."
                )
            conclusion = (
                "no significant difference" if dept_test["p_value"] >= alpha else "significant difference"
            )
            lines.append(f"   Conclusion: {conclusion}")

        verdict = analysis["verdict"]
        if verdict == "REASONABLE":
            verdict_text = "Verdict: REASONABLE - the results are consistent with a fair random draw."
            color = "green"
        elif verdict == "REVIEW RECOMMENDED":
            verdict_text = "Verdict: REVIEW RECOMMENDED - the results deviate significantly from expectations."
            color = "red"
        else:
            verdict_text = "Verdict: INSUFFICIENT DATA - not enough winners to run the tests."
            color = "yellow"
        lines.append("")
        lines.append(self._colorize(verdict_text, color, use_color))
        return lines
