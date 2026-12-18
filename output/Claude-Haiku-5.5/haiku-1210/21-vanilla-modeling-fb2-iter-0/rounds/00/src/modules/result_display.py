"""Result presentation, fairness report and TXT export."""

from datetime import datetime

from modules.fairness import FairnessAnalyzer, SIGNIFICANCE_LEVEL
from utils.file_utils import FileUtils

COLOR_RESET = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self):
        self._results = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {name: list(group) for name, group in results.items()}

    def _winner_line(self, index, winner):
        return (
            f"  {index}. {winner['name']} | ID: {winner['employee_id']} | "
            f"Dept: {winner['employee_id'][:2]} | Points: {winner['score']} | "
            f"Tenure: {winner['tenure']} months"
        )

    def _result_lines(self, use_color=False):
        if not self._results:
            return ["No draw results available."]
        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = ""
            reset = ""
            if use_color and position < len(PRIZE_COLORS):
                color = PRIZE_COLORS[position]
                reset = COLOR_RESET
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append("  (no winners)")
            for index, winner in enumerate(winners, start=1):
                lines.append(f"{color}{self._winner_line(index, winner)}{reset}")
            lines.append("")
        return lines

    def display_results(self, use_color=True):
        """Print winners grouped by prize with per-prize colors."""
        print("\n".join(self._result_lines(use_color=use_color)))

    @staticmethod
    def _verdict(p_value):
        if p_value is None:
            return "Not applicable"
        if p_value > SIGNIFICANCE_LEVEL:
            return "Statistically consistent with randomness"
        return "Statistically significant deviation (p <= 0.05)"

    def _fairness_lines(self, employees):
        report = self._analyzer.analyze(employees, self._results)
        lines = [
            "=" * 60,
            "Fairness Report",
            f"Generated at: {report.generated_at:%Y-%m-%d %H:%M:%S}",
            "-" * 60,
        ]
        if report.winner_count == 0:
            lines.append("No winners were drawn; fairness tests are not applicable.")
            lines.append("=" * 60)
            return lines

        lines.append(f"Total winner records: {report.winner_count}")
        lines.append("")
        lines.append("[Z-test] Winners' mean participation points vs overall mean")
        lines.append(f"  Winners' mean points: {report.winner_mean_points:.4f}")
        lines.append(f"  Overall mean points:  {report.overall_mean_points:.4f}")
        lines.append(f"  Z statistic: {report.z_statistic:.4f}")
        lines.append(f"  p-value: {report.z_p_value:.4f}")
        lines.append(f"  Result: {self._verdict(report.z_p_value)}")
        lines.append("")
        lines.append("[Chi-square test] Department winner ratio vs department proportion")
        lines.append(
            f"  chi2 = {report.chi2_statistic:.4f}, df = {report.chi2_df}, "
            f"p-value = {report.chi2_p_value:.4f}"
        )
        lines.append("  Dept | Headcount | Proportion | Winners | Expected")
        for row in report.departments:
            lines.append(
                f"  {row.code:<4} | {row.headcount:>9} | {row.proportion * 100:>9.2f}% | "
                f"{row.winners:>7} | {row.expected:>8.2f}"
            )
        lines.append(f"  Result: {self._verdict(report.chi2_p_value)}")
        lines.append("-" * 60)
        if report.is_consistent_with_randomness:
            conclusion = "Statistically consistent with randomness"
        else:
            conclusion = "Not statistically consistent with randomness (review recommended)"
        lines.append(f"Overall conclusion: {conclusion}")
        lines.append("=" * 60)
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full text of the TXT report."""
        header = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        body = self._result_lines(use_color=False)
        fairness = self._fairness_lines(employees)
        return "\n".join(header + body + fairness) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_report(content)
