"""Result presentation: colored winner listing, fairness report and TXT export."""

from datetime import datetime

from modules.employee_manager import get_department_code
from modules.fairness_analyzer import FairnessAnalyzer
from utils.file_utils import FileUtils


class ResultDisplay:
    RESET = "\033[0m"
    # Colors by prize position: First = red, Second = blue, Third = green, others default.
    PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]

    def __init__(self):
        self._results = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery (order preserved)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def display_results(self):
        """Print winners grouped by prize with colors."""
        print(self._build_results_text(colored=True))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print(self._build_fairness_text(employees))

    def generate_report_content(self, employees):
        """Return the full TXT report content (results and fairness report)."""
        parts = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY REPORT",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            self._build_results_text(colored=False),
            "",
            self._build_fairness_text(employees),
        ]
        return "\n".join(parts) + "\n"

    def save_report(self, employees):
        """Save the TXT report with a timestamped file name and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped_text("lottery_report", content)

    # --------------------------------------------------------------- helpers
    def _build_results_text(self, colored):
        if not self._results:
            return "No draw results available."
        header = (f"{'Index':>5}  {'Name':<12}  {'Employee ID':<12}  {'Dept':<6}  "
                  f"{'Points':>8}  {'Tenure(m)':>10}")
        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = ""
            if colored and position < len(self.PRIZE_COLORS):
                color = self.PRIZE_COLORS[position]
            reset = self.RESET if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append("  No winners (draw terminated or no eligible candidates).")
            else:
                lines.append(header)
                lines.append("-" * len(header))
                for idx, winner in enumerate(winners, start=1):
                    lines.append(
                        f"{winner.get('index', idx):>5}  {winner['name']:<12}  "
                        f"{winner['employee_id']:<12}  "
                        f"{get_department_code(winner['employee_id']):<6}  "
                        f"{winner['score']:>8}  {winner['tenure']:>10}"
                    )
            lines.append("")
        return "\n".join(lines).rstrip()

    def _build_fairness_text(self, employees):
        report = self._analyzer.analyze(employees, self._results)
        lines = [
            "=== FAIRNESS REPORT ===",
            f"Generated at: {report['generated_at']}",
        ]
        if report["winner_count"] == 0:
            lines.append("No winners to evaluate.")
        else:
            lines.append(f"Winning entries evaluated: {report['winner_count']}")
            lines.append(f"Mean participation points of winners: {report['winner_mean_points']:.2f}")
            lines.append(f"Overall mean participation points: {report['overall_mean_points']:.2f}")
            if report["points_p_value"] is None:
                lines.append("Points test: skipped (at least 2 winning entries are required).")
            else:
                lines.append(
                    f"Points test (one-sample t-test): t = {report['points_t']:.4f}, "
                    f"p-value = {report['points_p_value']:.4f}")
            if report["dept_p_value"] is None:
                lines.append("Department test: skipped (fewer than 2 departments).")
            else:
                lines.append(
                    f"Department test (chi-square goodness-of-fit): chi2 = {report['dept_chi2']:.4f}, "
                    f"df = {report['dept_df']}, p-value = {report['dept_p_value']:.4f}")
            lines.append("Department breakdown:")
            lines.append(f"  {'Dept':<6} {'Headcount':>9} {'Share':>8} {'Winners':>8} "
                         f"{'Win ratio':>10} {'Expected':>9}")
            for row in report["department_rows"]:
                lines.append(
                    f"  {row['code']:<6} {row['headcount']:>9} {row['share'] * 100:>7.2f}% "
                    f"{row['winners']:>8} {row['win_ratio'] * 100:>9.2f}% {row['expected']:>9.2f}")
        for warning in report["warnings"]:
            lines.append(f"Warning: {warning}")
        if report["is_reasonable"]:
            lines.append("Conclusion: RESULT REASONABLE (no significant deviation at the 0.05 level).")
        else:
            lines.append("Conclusion: RESULT NEEDS REVIEW (significant deviation or insufficient data).")
        return "\n".join(lines)
