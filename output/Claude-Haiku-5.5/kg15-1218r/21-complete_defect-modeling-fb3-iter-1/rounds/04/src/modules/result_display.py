"""Result presentation, fairness report generation and TXT export."""

from datetime import datetime

from modules.fairness_analyzer import FairnessAnalyzer
from utils.file_utils import FileUtils

RESET = "\033[0m"
RANK_COLORS = {
    1: "\033[31m",  # First Prize: red
    2: "\033[34m",  # Second Prize: blue
    3: "\033[32m",  # Third Prize: green
}
# Saved file name: lottery_results_report_<YYYYmmdd_HHMMSS>.txt
RESULT_FILE_PREFIX = "lottery_results_report"


class ResultDisplay:
    """Displays draw results and fairness reports."""

    def __init__(self):
        self._results: dict[str, list[dict]] = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self, use_color: bool = True) -> None:
        """Print winners grouped by prize with per-prize colors."""
        print(self._format_results(use_color))

    def display_fairness_report(self, employees) -> None:
        """Print the fairness report in English."""
        print(self._format_fairness(employees))

    def generate_report_content(self, employees) -> str:
        """Plain text content for the TXT file (results plus fairness)."""
        parts = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            self._format_results(use_color=False),
            "",
            self._format_fairness(employees),
            "",
        ]
        return "\n".join(parts)

    def save_report(self, employees) -> str:
        """Save the TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path(RESULT_FILE_PREFIX, "txt")
        self._file_utils.write_text(path, content)
        return path

    # ----- Formatting helpers ----------------------------------------------
    def _format_results(self, use_color: bool) -> str:
        if not self._results:
            return "No draw results available."
        lines = ["=== Draw Results ==="]
        header = (
            f"{'No.':<6}{'Name':<16}{'Employee ID':<14}"
            f"{'Dept':<6}{'Points':<9}{'Tenure(m)':<10}"
        )
        for rank, (prize_name, winners) in enumerate(self._results.items(), start=1):
            color = RANK_COLORS.get(rank, "") if use_color else ""

            def paint(text: str, color: str = color) -> str:
                return f"{color}{text}{RESET}" if color else text

            lines.append(paint(f"--- {prize_name} ({len(winners)} winner(s)) ---"))
            if not winners:
                lines.append(paint("  No winners."))
                continue
            lines.append(paint(header))
            for index, win in enumerate(winners, start=1):
                row = (
                    f"{index:<6}{win['name']:<16}{win['employee_id']:<14}"
                    f"{win['employee_id'][:2]:<6}{win['score']:<9}{win['tenure']:<10}"
                )
                lines.append(paint(row))
        return "\n".join(lines)

    def _format_fairness(self, employees) -> str:
        analysis = self._analyzer.analyze(list(employees), self._results)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        ]
        if not analysis["available"]:
            lines.append(f"Fairness analysis unavailable: {analysis['reason']}")
            return "\n".join(lines)

        p_value = analysis["p_value"]
        z_conclusion = (
            "significant difference from the overall mean (p < 0.05)"
            if p_value < 0.05
            else "no significant difference from the overall mean (p >= 0.05)"
        )
        chi2_p = analysis["chi2_p_value"]
        chi2_conclusion = (
            "winner distribution differs from department proportions (p < 0.05)"
            if chi2_p < 0.05
            else "winner distribution is consistent with department proportions (p >= 0.05)"
        )
        lines.extend([
            f"Total employees: {analysis['total_employees']}",
            f"Unique winners: {analysis['winner_count']}",
            "",
            "Z-test (winners' mean participation points vs. overall mean):",
            f"  Winners' mean participation points: {analysis['winners_mean']:.4f}",
            f"  Overall mean participation points: {analysis['overall_mean']:.4f}",
            f"  Z-score: {analysis['z_score']:.4f}",
            f"  P-value (two-tailed): {p_value:.4f}",
            f"  Conclusion: {z_conclusion}",
            "",
            "Chi-squared test (department winner counts vs. department proportions):",
            f"  Chi-squared statistic: {analysis['chi2_statistic']:.4f}",
            f"  Degrees of freedom: {analysis['chi2_df']}",
            f"  P-value: {chi2_p:.4f}",
            f"  Conclusion: {chi2_conclusion}",
            "",
            "Department winner ratios vs. department proportions:",
            f"  {'Dept':<8}{'Winner Ratio':>14}{'Proportion':>12}"
            f"{'Observed':>10}{'Expected':>10}",
        ])
        for dept in analysis["departments"]:
            lines.append(
                f"  {dept['code']:<8}{dept['winner_ratio']:>14.4f}"
                f"{dept['proportion']:>12.4f}{dept['observed']:>10}"
                f"{dept['expected']:>10.2f}"
            )
        return "\n".join(lines)
